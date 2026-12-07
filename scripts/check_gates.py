#!/usr/bin/env python3
"""Check whether a diff touches gated paths that require human approval."""
import argparse
import fnmatch
import os
from pathlib import Path
import subprocess
import sys
import yaml


DEFAULT_GATES = {
    'ui_ux': [
        'app/**/*.tsx', 'app/**/*.jsx', 'components/**/*',
        'pages/**/*', 'src/components/**/*', 'src/pages/**/*',
        '**/*.css', '**/*.scss', '**/*.module.css',
        'public/**/*.{png,jpg,svg,webp}', '**/copy.ts', '**/metadata.ts'
    ],
    'patient_data': [
        'lib/patient/**/*', 'api/patients/**/*', 'api/intake/**/*',
        'lib/ehr/**/*', 'lib/integrations/**/*', 'api/forms/**/*',
        'services/patient/**/*', 'models/patient.ts', 'models/intake.ts'
    ],
    'auth_secrets': [
        'middleware/auth.ts', 'lib/auth/**/*', 'api/auth/**/*',
        'lib/session/**/*', 'lib/permissions/**/*', '.env*',
        'config/secrets.ts', 'lib/api-keys.ts'
    ],
    'deploy_infra': [
        'vercel.json', 'next.config.*', '.github/workflows/**/*',
        'Dockerfile*', 'docker-compose*.yml', 'terraform/**/*',
        'infrastructure/**/*', 'k8s/**/*', 'lib/csp.ts'
    ]
}


def load_gates_config(repo_root):
    """Load gates config from .f1/gates.yml or return defaults."""
    config_path = repo_root / '.f1' / 'gates.yml'
    if config_path.exists():
        try:
            with open(config_path) as f:
                config = yaml.safe_load(f) or {}
            return config.get('gates', DEFAULT_GATES)
        except Exception as e:
            print(f'Warning: Failed to load {config_path}: {e}', file=sys.stderr)
    return DEFAULT_GATES


def get_diff_files(base_ref='main'):
    """Get list of changed files in the current diff."""
    try:
        result = subprocess.run(
            ['git', 'diff', '--name-only', f'{base_ref}...HEAD'],
            capture_output=True, text=True, check=True
        )
        return [line.strip() for line in result.stdout.splitlines() if line.strip()]
    except subprocess.CalledProcessError as e:
        print(f'Error getting diff: {e.stderr}', file=sys.stderr)
        sys.exit(2)


def matches_any_glob(filepath, globs):
    """Check if filepath matches any of the glob patterns."""
    filepath_path = Path(filepath)
    filepath_str = str(filepath_path)
    
    for pattern in globs:
        # Handle brace expansion like *.{png,jpg,svg}
        if '{' in pattern and '}' in pattern:
            import re
            brace_match = re.search(r'\{([^}]+)\}', pattern)
            if brace_match:
                extensions = brace_match.group(1).split(',')
                for ext in extensions:
                    expanded_pattern = pattern.replace(brace_match.group(0), ext)
                    if matches_glob_pattern(filepath_str, expanded_pattern):
                        return True
                continue
        
        if matches_glob_pattern(filepath_str, pattern):
            return True
    
    return False


def matches_glob_pattern(filepath, pattern):
    """Match a single glob pattern, handling ** correctly."""
    import re
    
    if '**' not in pattern:
        # Simple case: use fnmatch
        return fnmatch.fnmatch(filepath, pattern)
    
    # For patterns with **, convert to a simpler regex
    # Split on /**/ or **/ or /**
    if '/**/' in pattern:
        # Pattern like 'api/**/patients'
        parts = pattern.split('/**/')
        # Must match all parts in order with any path components in between
        regex = parts[0]
        for part in parts[1:]:
            regex += '/.*/' + part
    elif pattern.startswith('**/'):
        # Pattern like '**/test.ts'
        suffix = pattern[3:]
        # Match anything ending with the suffix
        regex = '.*/' + suffix
    elif '/**' in pattern:
        # Pattern like 'api/**'
        prefix = pattern[:-3]
        # Match anything starting with the prefix
        regex = prefix + '/.*'
    elif pattern.endswith('/**/'):
        # Pattern like 'api/**/'
        prefix = pattern[:-4]
        regex = prefix + '/.*'
    else:
        # Pattern like 'app/**/*.tsx'
        # Split into prefix and suffix around /**
        parts = pattern.split('/**')
        if len(parts) == 2:
            prefix, suffix = parts
            # Escape regex chars in prefix/suffix
            prefix = re.escape(prefix)
            suffix_pattern = suffix.lstrip('/')
            # Convert * and ? in suffix
            suffix_pattern = suffix_pattern.replace('*', '[^/]*').replace('?', '[^/]')
            suffix_pattern = suffix_pattern.replace(r'\*', '[^/]*')  # In case re.escape touched it
            # Pattern: prefix + zero or more path components + suffix
            if suffix:
                regex = prefix + '/(?:.*/)?'  + suffix_pattern
            else:
                regex = prefix + '/.*'
        else:
            # Fallback
            regex = pattern.replace('**', '.*')
    
    # Escape special chars that aren't already part of our regex
    # But we already built the regex above, so just use it
    regex = '^' + regex + '$'
    
    try:
        return bool(re.match(regex, filepath))
    except:
        # Fallback to simple fnmatch
        return fnmatch.fnmatch(filepath, pattern.replace('**', '*'))


def check_gates(diff_files, gates_config, declared_gates=None):
    """
    Check which gates the diff touches.
    
    Returns:
        dict: {gate_name: [matched_files]}
    """
    touched_gates = {}
    
    for gate_name, patterns in gates_config.items():
        matched = [f for f in diff_files if matches_any_glob(f, patterns)]
        if matched:
            touched_gates[gate_name] = matched
    
    # If declared_gates is provided, check for mismatch
    if declared_gates is not None:
        declared_set = set(declared_gates)
        actual_set = set(touched_gates.keys())
        
        # Fail closed: if there's any disagreement, treat as gated
        if declared_set != actual_set:
            missing_declared = actual_set - declared_set
            extra_declared = declared_set - actual_set
            if missing_declared or extra_declared:
                return {
                    'mismatch': True,
                    'missing_in_declaration': list(missing_declared),
                    'declared_but_not_found': list(extra_declared),
                    'actual_touched': touched_gates
                }
    
    return touched_gates


def main():
    parser = argparse.ArgumentParser(description='Check gates for a diff')
    parser.add_argument('--base', default='main', help='Base ref for diff (default: main)')
    parser.add_argument('--declared', nargs='*', help='Declared gates from plan')
    parser.add_argument('--repo-root', type=Path, help='Repository root (default: git root)')
    parser.add_argument('--json', action='store_true', help='Output JSON format')
    args = parser.parse_args()
    
    if args.repo_root:
        repo_root = args.repo_root
    else:
        result = subprocess.run(['git', 'rev-parse', '--show-toplevel'],
                              capture_output=True, text=True, check=True)
        repo_root = Path(result.stdout.strip())
    
    os.chdir(repo_root)
    
    gates_config = load_gates_config(repo_root)
    diff_files = get_diff_files(args.base)
    
    if not diff_files:
        print('No files changed in diff.')
        return 0
    
    result = check_gates(diff_files, gates_config, args.declared)
    
    if isinstance(result, dict) and result.get('mismatch'):
        print('GATE CHECK FAILED: Declaration mismatch detected', file=sys.stderr)
        if result['missing_in_declaration']:
            print(f"  Gates touched but not declared: {', '.join(result['missing_in_declaration'])}", 
                  file=sys.stderr)
            for gate in result['missing_in_declaration']:
                files = result['actual_touched'].get(gate, [])
                print(f"    {gate}: {', '.join(files[:3])}", file=sys.stderr)
        if result['declared_but_not_found']:
            print(f"  Gates declared but not found: {', '.join(result['declared_but_not_found'])}", 
                  file=sys.stderr)
        return 1
    
    if args.json:
        import json
        print(json.dumps(result, indent=2))
    else:
        if result:
            print('Gates touched:', ', '.join(result.keys()))
            for gate_name, files in result.items():
                print(f'  {gate_name}: {len(files)} file(s)')
                for f in files[:3]:
                    print(f'    - {f}')
                if len(files) > 3:
                    print(f'    ... and {len(files) - 3} more')
            return 1
        else:
            print('No gates touched. Safe for autopilot merge.')
            return 0


if __name__ == '__main__':
    sys.exit(main())
