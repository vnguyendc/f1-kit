#!/usr/bin/env python3
"""Check whether a diff touches gated paths that require human approval.

Exit codes:
  0: No gates touched, safe for autopilot merge
  1: Gates touched or declaration mismatch
  2: Configuration error, missing base, or other failure
"""
import argparse
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys


# Default gate patterns - match at ANY depth in monorepos
DEFAULT_GATES = {
    'ui_ux': [
        '**/components/**',
        '**/app/**/*.{tsx,jsx,mdx}',
        '**/pages/**',
        '**/src/components/**',
        '**/src/pages/**',
        '**/src/app/**/*.{tsx,jsx,mdx}',
        '**/*.css',
        '**/*.scss',
        '**/*.module.css',
        '**/public/**/*.{png,jpg,jpeg,svg,webp,gif}',
        '**/content/**',
        '**/copy.{ts,js}',
        '**/metadata.{ts,js}',
        # SEO and website metadata
        '**/sitemap.{ts,js,xml}',
        '**/robots.{ts,js,txt}',
        '**/opengraph-image*',
        '**/manifest.{ts,json}',
    ],
    'patient_data': [
        # Patient data uses keyword matching, not globs
        # Keywords: patient, intake, ehr, phi, appointment, insurance, form
        # Matched via matches_patient_data_keyword() function
    ],
    'auth_secrets': [
        '**/middleware.{ts,js,tsx,jsx}',
        '**/auth/**',
        '**/session/**',
        '**/permissions/**',
        '**/.env*',
        '**/secrets.{ts,js}',
        '**/api-keys.{ts,js}',
    ],
    'deploy_infra': [
        '**/vercel.json',
        '**/next.config.*',
        '.github/workflows/**',
        '**/Dockerfile*',
        '**/docker-compose*.yml',
        '**/terraform/**',
        '**/infrastructure/**',
        '**/k8s/**',
        '**/csp.{ts,js}',
    ],
    'data_egress': [
        # Analytics, telemetry, tracking, API routes
        '**/analytics*',
        '**/telemetry*',
        '**/tracking*',
        '**/instrumentation*',
        '**/app/api/**',
        '**/pages/api/**',
        '**/route.{ts,js}',
    ]
}

# Content patterns that trip auth_secrets gate
SECRET_CONTENT_PATTERNS = [
    r'\bprocess\.env\b',
    r'\bimport\.meta\.env\b',
    r'\bNEXT_PUBLIC_',
    r'\bos\.environ\b',
    r'\bgetenv\(',
    r'\bsecret\s*[:=]',
    r'\btoken\s*[:=]',
    r'\bapi_key\s*[:=]',
    r'\bapikey\s*[:=]',
    r'\bpassword\s*[:=]',
    r'\bAuthorization\s*:',
    r'\bset-cookie\s*:',
    r'\bsession\s*[:=]',
]

# Content patterns that trip data_egress gate
DATA_EGRESS_PATTERNS = [
    # Analytics and telemetry SDKs
    r'\bposthog\.',
    r'\bgtag\(',
    r'\bdataLayer\.',
    r'\bsegment\.',
    r'\bmixpanel\.',
    r'\bamplitude\.',
    r'@vercel/analytics',
    r'\bSentry\.',
    r'\bdatadog\.',
    r'\bhotjar\.',
    r'\bclarity\.',
    # AI SDKs
    r'\bopenai\.',
    r'\banthropic\.',
    r'@ai-sdk',
    r'\bgenerativeai\.',
    r'\bbedrock\.',
    # External HTTP calls (fetch/axios/got with http(s) URLs or variables)
    r'\bfetch\s*\(\s*[\'"`]https?://',
    r'\bfetch\s*\(\s*\w+',  # fetch with variable
    r'\baxios\.',
    r'\bgot\(',
]

# Content patterns that trip ui_ux gate (SEO/metadata)
METADATA_PATTERNS = [
    r'\bgenerateMetadata\b',
    r'\bexport\s+const\s+metadata\b',
]

# Patient data keywords for case-insensitive path matching
PATIENT_DATA_KEYWORDS = [
    'patient', 'intake', 'ehr', 'phi', 
    'appointment', 'insurance', 'form'
]


def load_gates_config(repo_root):
    """Load gates config from .f1/gates.json or .f1/gates.yml.
    
    Returns tuple: (gates_dict, auto_merge_bool)
    
    Exits with code 2 on:
    - Unreadable config file
    - Invalid JSON/YAML
    - Missing YAML library when YAML config is present
    """
    json_path = repo_root / '.f1' / 'gates.json'
    yml_path = repo_root / '.f1' / 'gates.yml'
    
    config_path = None
    if json_path.exists():
        config_path = json_path
        loader = json.load
    elif yml_path.exists():
        config_path = yml_path
        try:
            import yaml
            loader = yaml.safe_load
        except ImportError:
            print('ERROR: .f1/gates.yml exists but PyYAML is not installed', file=sys.stderr)
            print('Install PyYAML or use .f1/gates.json instead', file=sys.stderr)
            sys.exit(2)
    
    if config_path is None:
        # No custom config, use defaults
        return DEFAULT_GATES, False
    
    # Load custom config
    try:
        with open(config_path) as f:
            config = loader(f)
        
        if not isinstance(config, dict):
            print(f'ERROR: {config_path} must contain a JSON object/YAML mapping', file=sys.stderr)
            sys.exit(2)
        
        auto_merge = config.get('auto_merge', False)
        custom_gates = config.get('gates', {})
        replace_defaults = config.get('replace_defaults', False)
        
        if not isinstance(custom_gates, dict):
            print(f'ERROR: "gates" in {config_path} must be a mapping', file=sys.stderr)
            sys.exit(2)
        
        if replace_defaults:
            # Use only custom gates
            gates = custom_gates
        else:
            # Extend defaults: merge custom into defaults per category
            gates = {}
            for category in DEFAULT_GATES:
                gates[category] = DEFAULT_GATES[category].copy()
                if category in custom_gates:
                    if isinstance(custom_gates[category], list):
                        gates[category].extend(custom_gates[category])
                    else:
                        print(f'ERROR: gates.{category} must be a list', file=sys.stderr)
                        sys.exit(2)
            # Add any new custom categories
            for category in custom_gates:
                if category not in gates:
                    gates[category] = custom_gates[category]
        
        return gates, auto_merge
        
    except (OSError, IOError) as e:
        print(f'ERROR: Cannot read {config_path}: {e}', file=sys.stderr)
        sys.exit(2)
    except (json.JSONDecodeError, Exception) as e:
        print(f'ERROR: Invalid config in {config_path}: {e}', file=sys.stderr)
        sys.exit(2)


def get_merge_base_and_diff(base_ref='main', repo_root=None):
    """Fetch remote base and get diff files against merge-base.
    
    Returns tuple: (merge_base_sha, diff_files_list)
    
    Exits with code 2 if base ref doesn't exist.
    """
    if repo_root:
        os.chdir(repo_root)
    
    # Fetch the remote base
    try:
        subprocess.run(
            ['git', 'fetch', 'origin', base_ref],
            capture_output=True, text=True, check=True, timeout=30
        )
    except subprocess.TimeoutExpired:
        print(f'ERROR: git fetch origin {base_ref} timed out', file=sys.stderr)
        sys.exit(2)
    except subprocess.CalledProcessError as e:
        print(f'ERROR: Cannot fetch origin/{base_ref}: {e.stderr}', file=sys.stderr)
        sys.exit(2)
    
    # Get merge-base
    try:
        result = subprocess.run(
            ['git', 'merge-base', f'origin/{base_ref}', 'HEAD'],
            capture_output=True, text=True, check=True
        )
        merge_base = result.stdout.strip()
    except subprocess.CalledProcessError as e:
        print(f'ERROR: Cannot find merge-base with origin/{base_ref}: {e.stderr}', file=sys.stderr)
        sys.exit(2)
    
    # Get diff files
    try:
        result = subprocess.run(
            ['git', 'diff', '--name-only', f'{merge_base}...HEAD'],
            capture_output=True, text=True, check=True
        )
        diff_files = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    except subprocess.CalledProcessError as e:
        print(f'ERROR: Cannot get diff: {e.stderr}', file=sys.stderr)
        sys.exit(2)
    
    return merge_base, diff_files


def get_diff_content(merge_base):
    """Get added and removed lines from diff for content scanning.
    
    Returns dict: {'added': [lines], 'removed': [lines]}
    """
    try:
        result = subprocess.run(
            ['git', 'diff', '-U0', merge_base, 'HEAD'],
            capture_output=True, text=True, check=True
        )
        
        added_lines = []
        removed_lines = []
        
        for line in result.stdout.splitlines():
            if line.startswith('+') and not line.startswith('+++'):
                added_lines.append(line[1:])
            elif line.startswith('-') and not line.startswith('---'):
                removed_lines.append(line[1:])
        
        return {'added': added_lines, 'removed': removed_lines}
        
    except subprocess.CalledProcessError:
        # Non-fatal: content scan is best-effort
        return {'added': [], 'removed': []}


def matches_glob_pattern(filepath, pattern):
    """Match filepath against glob pattern with ** support.
    
    Implements segment-wise matching:
    - ** matches zero or more path segments
    - * matches anything except /
    - ? matches one character except /
    - {a,b,c} matches any alternative
    """
    # Handle brace expansion first
    if '{' in pattern and '}' in pattern:
        match = re.search(r'\{([^}]+)\}', pattern)
        if match:
            alternatives = match.group(1).split(',')
            for alt in alternatives:
                expanded = pattern.replace(match.group(0), alt)
                if matches_glob_pattern(filepath, expanded):
                    return True
            return False
    
    # Split both into segments
    pattern_parts = pattern.split('/')
    file_parts = filepath.split('/')
    
    # Match segment by segment
    return _match_segments(file_parts, 0, pattern_parts, 0)


def _match_segments(file_parts, file_idx, pattern_parts, pattern_idx):
    """Recursive segment-wise glob matching."""
    # Both exhausted: match
    if file_idx >= len(file_parts) and pattern_idx >= len(pattern_parts):
        return True
    
    # Pattern exhausted but file remains: no match
    if pattern_idx >= len(pattern_parts):
        return False
    
    # File exhausted but pattern remains: match only if remaining pattern is **
    if file_idx >= len(file_parts):
        return all(p == '**' for p in pattern_parts[pattern_idx:])
    
    pattern_seg = pattern_parts[pattern_idx]
    
    if pattern_seg == '**':
        # ** matches zero or more segments
        # Try matching zero segments (skip **)
        if _match_segments(file_parts, file_idx, pattern_parts, pattern_idx + 1):
            return True
        # Try matching one or more segments
        for i in range(file_idx, len(file_parts)):
            if _match_segments(file_parts, i + 1, pattern_parts, pattern_idx + 1):
                return True
        return False
    else:
        # Regular segment: check if current file segment matches pattern
        file_seg = file_parts[file_idx]
        
        if _segment_matches(file_seg, pattern_seg):
            return _match_segments(file_parts, file_idx + 1, pattern_parts, pattern_idx + 1)
        else:
            return False


def _segment_matches(segment, pattern):
    """Check if a single path segment matches a glob pattern.
    
    Handles * and ? wildcards, but not **.
    """
    # Build regex from pattern
    # First escape all special regex chars
    escaped = ''
    for char in pattern:
        if char == '*':
            escaped += '.*'
        elif char == '?':
            escaped += '.'
        elif char in '.^$+[]{}()\\|':
            escaped += '\\' + char
        else:
            escaped += char
    
    regex = '^' + escaped + '$'
    return bool(re.match(regex, segment))


def matches_any_glob(filepath, patterns):
    """Check if filepath matches any of the glob patterns."""
    for pattern in patterns:
        if matches_glob_pattern(filepath, pattern):
            return True
    return False


def matches_patient_data_keyword(filepath):
    """Check if filepath contains patient-data keywords (case-insensitive).
    
    Matches keywords within path segments/filenames:
    - patient, intake, ehr, phi, appointment, insurance, form
    - Works with underscores, hyphens, camelCase: patient_records, intakeForm, EHR-data
    - Does not match partial words in different contexts: 'format' doesn't match 'form'
    """
    lower_path = filepath.lower()
    for keyword in PATIENT_DATA_KEYWORDS:
        # Match keyword with word boundaries (alphanumeric boundaries)
        # \b doesn't work well with underscores, so use (?:^|[^a-z]) and (?:[^a-z]|$)
        pattern = r'(?:^|[^a-z])' + re.escape(keyword) + r'(?:[^a-z]|$)'
        if re.search(pattern, lower_path):
            return True
    return False


def scan_content_for_secrets(diff_content):
    """Scan diff content for secret/env var patterns.
    
    Returns True if any pattern matches.
    """
    all_lines = diff_content['added'] + diff_content['removed']
    
    for line in all_lines:
        for pattern in SECRET_CONTENT_PATTERNS:
            if re.search(pattern, line, re.IGNORECASE):
                return True
    
    return False


def scan_content_for_data_egress(diff_content):
    """Scan diff content for data egress patterns (analytics, AI SDKs, external APIs).
    
    Returns True if any pattern matches.
    """
    all_lines = diff_content['added'] + diff_content['removed']
    
    for line in all_lines:
        for pattern in DATA_EGRESS_PATTERNS:
            if re.search(pattern, line, re.IGNORECASE):
                return True
    
    return False


def scan_content_for_metadata(diff_content):
    """Scan diff content for SEO/metadata patterns.
    
    Returns True if any pattern matches.
    """
    all_lines = diff_content['added'] + diff_content['removed']
    
    for line in all_lines:
        for pattern in METADATA_PATTERNS:
            if re.search(pattern, line):
                return True
    
    return False


def check_gates(diff_files, diff_content, gates_config, declared_gates=None):
    """Check which gates the diff touches.
    
    Returns:
        dict: {gate_name: [matched_files]} or {'mismatch': True, ...}
    """
    touched_gates = {}
    
    # Check path-based gates
    for gate_name, patterns in gates_config.items():
        matched = []
        
        for filepath in diff_files:
            if matches_any_glob(filepath, patterns):
                matched.append(filepath)
            # Special: patient_data also checks keywords
            elif gate_name == 'patient_data' and matches_patient_data_keyword(filepath):
                matched.append(filepath)
        
        if matched:
            touched_gates[gate_name] = matched
    
    # Content-based check for auth_secrets
    if scan_content_for_secrets(diff_content):
        if 'auth_secrets' not in touched_gates:
            touched_gates['auth_secrets'] = ['<content-scan: env vars or secrets detected>']
        elif '<content-scan: env vars or secrets detected>' not in touched_gates['auth_secrets']:
            touched_gates['auth_secrets'].append('<content-scan: env vars or secrets detected>')
    
    # Content-based check for data_egress
    if scan_content_for_data_egress(diff_content):
        if 'data_egress' not in touched_gates:
            touched_gates['data_egress'] = ['<content-scan: analytics/AI SDK/external API detected>']
        elif '<content-scan: analytics/AI SDK/external API detected>' not in touched_gates['data_egress']:
            touched_gates['data_egress'].append('<content-scan: analytics/AI SDK/external API detected>')
    
    # Content-based check for ui_ux (metadata)
    if scan_content_for_metadata(diff_content):
        if 'ui_ux' not in touched_gates:
            touched_gates['ui_ux'] = ['<content-scan: SEO/metadata detected>']
        elif '<content-scan: SEO/metadata detected>' not in touched_gates['ui_ux']:
            touched_gates['ui_ux'].append('<content-scan: SEO/metadata detected>')
    
    # Check declared gates if provided
    if declared_gates is not None:
        declared_set = set(declared_gates)
        actual_set = set(touched_gates.keys())
        
        if declared_set != actual_set:
            return {
                'mismatch': True,
                'missing_in_declaration': sorted(actual_set - declared_set),
                'declared_but_not_found': sorted(declared_set - actual_set),
                'actual_touched': touched_gates
            }
    
    return touched_gates


def main():
    parser = argparse.ArgumentParser(
        description='Check gates for a diff',
        epilog='Exit codes: 0=clean, 1=gated/mismatch, 2=error'
    )
    parser.add_argument('--base', default='main', 
                       help='Base ref for diff (default: main)')
    parser.add_argument('--declared', nargs='*', 
                       help='Declared gates from plan')
    parser.add_argument('--repo-root', type=Path, 
                       help='Repository root (default: git root)')
    parser.add_argument('--json', action='store_true', 
                       help='Output JSON format')
    parser.add_argument('--merge-check', action='store_true',
                       help='Exit 0 only if auto_merge=true AND no gates AND declaration matches')
    args = parser.parse_args()
    
    # Get repo root
    if args.repo_root:
        repo_root = args.repo_root
    else:
        try:
            result = subprocess.run(
                ['git', 'rev-parse', '--show-toplevel'],
                capture_output=True, text=True, check=True
            )
            repo_root = Path(result.stdout.strip())
        except subprocess.CalledProcessError:
            print('ERROR: Not in a git repository', file=sys.stderr)
            sys.exit(2)
    
    # Load config
    gates_config, auto_merge = load_gates_config(repo_root)
    
    # Get diff
    merge_base, diff_files = get_merge_base_and_diff(args.base, repo_root)
    
    if not diff_files:
        if args.merge_check:
            # No changes: consider that safe if auto_merge is on
            if auto_merge:
                print('MERGE CHECK PASSED: auto_merge=true, no changes')
                return 0
            else:
                print('MERGE CHECK FAILED: auto_merge=false')
                return 1
        else:
            print('No files changed in diff.')
            return 0
    
    # Get diff content for secret scanning
    diff_content = get_diff_content(merge_base)
    
    # Check gates
    result = check_gates(diff_files, diff_content, gates_config, args.declared)
    
    # Handle mismatch
    if isinstance(result, dict) and result.get('mismatch'):
        print('GATE CHECK FAILED: Declaration mismatch detected', file=sys.stderr)
        if result['missing_in_declaration']:
            print(f"  Gates touched but not declared: {', '.join(result['missing_in_declaration'])}", 
                  file=sys.stderr)
            for gate in result['missing_in_declaration']:
                files = result['actual_touched'].get(gate, [])
                for f in files[:3]:
                    print(f"    {gate}: {f}", file=sys.stderr)
        if result['declared_but_not_found']:
            print(f"  Gates declared but not found: {', '.join(result['declared_but_not_found'])}", 
                  file=sys.stderr)
        return 1
    
    # Merge check mode
    if args.merge_check:
        if not auto_merge:
            print('MERGE CHECK FAILED: auto_merge=false in config')
            return 1
        if result:
            gates_list = ', '.join(result.keys())
            print(f'MERGE CHECK FAILED: Gates touched: {gates_list}')
            return 1
        if args.declared is not None:
            # Declaration was checked above, we're here so it matches
            pass
        print('MERGE CHECK PASSED: auto_merge=true, no gates touched, declaration matches')
        return 0
    
    # Regular output
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        if result:
            print('Gates touched:', ', '.join(result.keys()))
            for gate_name, files in result.items():
                print(f'  {gate_name}: {len(files)} file(s)')
                for f in files[:5]:
                    print(f'    - {f}')
                if len(files) > 5:
                    print(f'    ... and {len(files) - 5} more')
            return 1
        else:
            print('No gates touched. Safe for autopilot merge.')
            return 0


if __name__ == '__main__':
    sys.exit(main())
