#!/usr/bin/env python3
"""Unit tests for the gate-check script."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

# Import after adding to path
import check_gates
from check_gates import (
    matches_glob_pattern,
    matches_any_glob,
    matches_patient_data_keyword,
    scan_content_for_secrets,
    DEFAULT_GATES
)


class GlobMatchingTests(unittest.TestCase):
    """Test the segment-wise glob matcher."""
    
    def test_simple_wildcard(self):
        """* matches within a segment."""
        self.assertTrue(matches_glob_pattern('app/page.tsx', 'app/*.tsx'))
        self.assertFalse(matches_glob_pattern('app/sub/page.tsx', 'app/*.tsx'))
    
    def test_double_star_prefix(self):
        """**/path matches at any depth."""
        self.assertTrue(matches_glob_pattern('app/page.tsx', '**/page.tsx'))
        self.assertTrue(matches_glob_pattern('src/app/page.tsx', '**/page.tsx'))
        self.assertTrue(matches_glob_pattern('apps/x/src/app/page.tsx', '**/page.tsx'))
    
    def test_double_star_suffix(self):
        """path/** matches everything under path."""
        self.assertTrue(matches_glob_pattern('app/page.tsx', 'app/**'))
        self.assertTrue(matches_glob_pattern('app/sub/page.tsx', 'app/**'))
    
    def test_double_star_middle(self):
        """path/**/file matches with any intermediate depth."""
        self.assertTrue(matches_glob_pattern('app/page.tsx', '**/app/**/*.tsx'))
        self.assertTrue(matches_glob_pattern('apps/x/src/app/page.tsx', '**/app/**/*.tsx'))
        self.assertTrue(matches_glob_pattern('apps/x/app/sub/page.tsx', '**/app/**/*.tsx'))
    
    def test_brace_expansion(self):
        """{a,b,c} matches alternatives."""
        self.assertTrue(matches_glob_pattern('page.tsx', '*.{tsx,jsx}'))
        self.assertTrue(matches_glob_pattern('page.jsx', '*.{tsx,jsx}'))
        self.assertFalse(matches_glob_pattern('page.ts', '*.{tsx,jsx}'))
    
    def test_monorepo_component_paths(self):
        """Monorepo paths match new defaults."""
        monorepo_paths = [
            'apps/annahealth-landing/src/components/Hero.tsx',
            'apps/annahealth-landing/src/app/menopause-check/page.tsx',
            'apps/api/src/middleware.ts',
            'apps/annahealth-landing/vercel.json',
            'apps/web/next.config.js',
        ]
        
        for path in monorepo_paths:
            # Should match with ** prefix patterns
            self.assertTrue(
                matches_any_glob(path, DEFAULT_GATES['ui_ux']) or
                matches_any_glob(path, DEFAULT_GATES['auth_secrets']) or
                matches_any_glob(path, DEFAULT_GATES['deploy_infra']),
                f'{path} should match a default gate'
            )


class PatientDataKeywordTests(unittest.TestCase):
    """Test patient-data keyword matching."""
    
    def test_patient_keyword(self):
        """Patient keyword matches case-insensitive."""
        self.assertTrue(matches_patient_data_keyword('lib/patient/records.ts'))
        self.assertTrue(matches_patient_data_keyword('api/Patient/create.ts'))
        self.assertTrue(matches_patient_data_keyword('services/PATIENT_data.ts'))
    
    def test_intake_keyword(self):
        """Intake keyword matches."""
        self.assertTrue(matches_patient_data_keyword('api/intake/form.ts'))
        self.assertTrue(matches_patient_data_keyword('lib/Intake_Service.ts'))
    
    def test_other_keywords(self):
        """EHR, PHI, appointment, insurance, form keywords match."""
        keywords = ['ehr', 'phi', 'appointment', 'insurance', 'form']
        for kw in keywords:
            self.assertTrue(matches_patient_data_keyword(f'api/{kw}/handler.ts'))
            self.assertTrue(matches_patient_data_keyword(f'lib/{kw.upper()}_module.ts'))
    
    def test_no_match(self):
        """Regular paths don't match."""
        self.assertFalse(matches_patient_data_keyword('lib/utils/format.ts'))
        self.assertFalse(matches_patient_data_keyword('api/users/list.ts'))


class ContentScanningTests(unittest.TestCase):
    """Test secret/env var content scanning."""
    
    def test_process_env(self):
        """process.env triggers auth_secrets."""
        content = {
            'added': ['const key = process.env.API_KEY'],
            'removed': []
        }
        self.assertTrue(scan_content_for_secrets(content))
    
    def test_import_meta_env(self):
        """import.meta.env triggers auth_secrets."""
        content = {
            'added': ['const url = import.meta.env.VITE_API_URL'],
            'removed': []
        }
        self.assertTrue(scan_content_for_secrets(content))
    
    def test_next_public(self):
        """NEXT_PUBLIC_ env vars trigger."""
        content = {
            'added': ['NEXT_PUBLIC_API_URL=https://api.example.com'],
            'removed': []
        }
        self.assertTrue(scan_content_for_secrets(content))
    
    def test_secret_assignment(self):
        """secret = or token = triggers."""
        for pattern in ['secret =', 'token =', 'api_key =', 'password =']:
            content = {
                'added': [f'const {pattern} "value"'],
                'removed': []
            }
            self.assertTrue(scan_content_for_secrets(content), f'{pattern} should trigger')
    
    def test_authorization_header(self):
        """Authorization: header triggers."""
        content = {
            'added': ['Authorization: Bearer token123'],
            'removed': []
        }
        self.assertTrue(scan_content_for_secrets(content))
    
    def test_clean_code(self):
        """Regular code doesn't trigger."""
        content = {
            'added': ['const util = require("./utils")', 'export function format(date) {}'],
            'removed': []
        }
        self.assertFalse(scan_content_for_secrets(content))


class DataEgressContentTests(unittest.TestCase):
    """Test data egress content scanning (analytics, AI, external APIs)."""
    
    def test_posthog_capture(self):
        """posthog.capture triggers data_egress."""
        from check_gates import scan_content_for_data_egress
        content = {
            'added': ['posthog.capture("event", { property: value })'],
            'removed': []
        }
        self.assertTrue(scan_content_for_data_egress(content))
    
    def test_gtag(self):
        """gtag() triggers data_egress."""
        from check_gates import scan_content_for_data_egress
        content = {
            'added': ['gtag("event", "conversion", {})'],
            'removed': []
        }
        self.assertTrue(scan_content_for_data_egress(content))
    
    def test_analytics_sdks(self):
        """Various analytics SDKs trigger."""
        from check_gates import scan_content_for_data_egress
        sdks = ['segment.track', 'mixpanel.track', 'amplitude.track', 'dataLayer.push', 
                'Sentry.captureException', 'datadog.rum', 'hotjar.identify', 'clarity.identify']
        for sdk in sdks:
            content = {
                'added': [f'{sdk}("data")'],
                'removed': []
            }
            self.assertTrue(scan_content_for_data_egress(content), f'{sdk} should trigger')
    
    def test_vercel_analytics(self):
        """@vercel/analytics import triggers."""
        from check_gates import scan_content_for_data_egress
        content = {
            'added': ['import { Analytics } from "@vercel/analytics/react"'],
            'removed': []
        }
        self.assertTrue(scan_content_for_data_egress(content))
    
    def test_ai_sdks(self):
        """AI SDK calls trigger."""
        from check_gates import scan_content_for_data_egress
        sdks = ['openai.chat', 'anthropic.messages', 'generativeai.generateContent', 'bedrock.invoke']
        for sdk in sdks:
            content = {
                'added': [f'const result = await {sdk}(prompt)'],
                'removed': []
            }
            self.assertTrue(scan_content_for_data_egress(content), f'{sdk} should trigger')
    
    def test_ai_sdk_import(self):
        """@ai-sdk import triggers."""
        from check_gates import scan_content_for_data_egress
        content = {
            'added': ['import { generateText } from "@ai-sdk/openai"'],
            'removed': []
        }
        self.assertTrue(scan_content_for_data_egress(content))
    
    def test_fetch_absolute_url(self):
        """fetch with absolute URL triggers."""
        from check_gates import scan_content_for_data_egress
        content = {
            'added': ['const res = await fetch("https://api.external.com/data")'],
            'removed': []
        }
        self.assertTrue(scan_content_for_data_egress(content))
    
    def test_fetch_variable(self):
        """fetch with variable triggers."""
        from check_gates import scan_content_for_data_egress
        content = {
            'added': ['const res = await fetch(apiUrl)'],
            'removed': []
        }
        self.assertTrue(scan_content_for_data_egress(content))
    
    def test_axios_calls(self):
        """axios calls trigger."""
        from check_gates import scan_content_for_data_egress
        content = {
            'added': ['axios.post(url, data)'],
            'removed': []
        }
        self.assertTrue(scan_content_for_data_egress(content))
    
    def test_clean_internal_code(self):
        """Internal code doesn't trigger."""
        from check_gates import scan_content_for_data_egress
        content = {
            'added': ['const data = await db.query()', 'export function analyze() {}'],
            'removed': []
        }
        self.assertFalse(scan_content_for_data_egress(content))


class MetadataContentTests(unittest.TestCase):
    """Test SEO/metadata content scanning."""
    
    def test_generate_metadata(self):
        """generateMetadata function triggers ui_ux."""
        from check_gates import scan_content_for_metadata
        content = {
            'added': ['export async function generateMetadata() {'],
            'removed': []
        }
        self.assertTrue(scan_content_for_metadata(content))
    
    def test_metadata_export(self):
        """export const metadata triggers ui_ux."""
        from check_gates import scan_content_for_metadata
        content = {
            'added': ['export const metadata = { title: "Page" }'],
            'removed': []
        }
        self.assertTrue(scan_content_for_metadata(content))
    
    def test_clean_code(self):
        """Regular code doesn't trigger."""
        from check_gates import scan_content_for_metadata
        content = {
            'added': ['const meta = { some: "data" }', 'function getData() {}'],
            'removed': []
        }
        self.assertFalse(scan_content_for_metadata(content))


class IntegrationTests(unittest.TestCase):
    """Integration tests with real git repos."""
    
    def setUp(self):
        """Create a temporary git repo for testing."""
        self.temp_dir = tempfile.mkdtemp()
        self.repo = Path(self.temp_dir) / 'test-repo'
        self.repo.mkdir()
        
        # Initialize git
        subprocess.run(['git', 'init', '-b', 'main'], cwd=self.repo, check=True,
                      capture_output=True)
        subprocess.run(['git', 'config', 'user.email', 'test@test.com'], 
                      cwd=self.repo, check=True, capture_output=True)
        subprocess.run(['git', 'config', 'user.name', 'Test'], 
                      cwd=self.repo, check=True, capture_output=True)
        
        # Set up a fake remote (point to itself)
        subprocess.run(['git', 'remote', 'add', 'origin', str(self.repo / '.git')],
                      cwd=self.repo, check=True, capture_output=True)
        
        # Initial commit
        (self.repo / 'README.md').write_text('# Test Repo')
        subprocess.run(['git', 'add', '.'], cwd=self.repo, check=True,
                      capture_output=True)
        subprocess.run(['git', 'commit', '-m', 'Initial'], cwd=self.repo,
                      check=True, capture_output=True)
        
        # Create feature branch
        subprocess.run(['git', 'checkout', '-b', 'feature'], cwd=self.repo,
                      check=True, capture_output=True)
    
    def tearDown(self):
        """Clean up temp directory."""
        shutil.rmtree(self.temp_dir, ignore_errors=True)
    
    def commit_change(self, file_path, content):
        """Helper to commit a file change."""
        full_path = self.repo / file_path
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_text(content)
        subprocess.run(['git', 'add', '.'], cwd=self.repo, check=True,
                      capture_output=True)
        subprocess.run(['git', 'commit', '-m', f'Update {file_path}'], 
                      cwd=self.repo, check=True, capture_output=True)
    
    def run_check_gates(self, *args):
        """Helper to run check_gates script."""
        cmd = [sys.executable, str(ROOT / 'scripts/check_gates.py'),
               '--repo-root', str(self.repo), '--base', 'main'] + list(args)
        result = subprocess.run(cmd, capture_output=True, text=True)
        return result
    
    def test_monorepo_ui_component(self):
        """Monorepo component path trips UI gate."""
        self.commit_change(
            'apps/annahealth-landing/src/components/Hero.tsx',
            'export function Hero() { return <div>Hero</div>; }'
        )
        result = self.run_check_gates()
        self.assertEqual(result.returncode, 1)
        self.assertIn('ui_ux', result.stdout)
    
    def test_monorepo_app_page(self):
        """Monorepo app page trips UI gate."""
        self.commit_change(
            'apps/annahealth-landing/src/app/menopause-check/page.tsx',
            'export default function Page() { return <div>Check</div>; }'
        )
        result = self.run_check_gates()
        self.assertEqual(result.returncode, 1)
        self.assertIn('ui_ux', result.stdout)
    
    def test_monorepo_middleware(self):
        """Monorepo middleware trips auth gate."""
        self.commit_change(
            'apps/api/src/middleware.ts',
            'export function middleware(req) { return next(); }'
        )
        result = self.run_check_gates()
        self.assertEqual(result.returncode, 1)
        self.assertIn('auth_secrets', result.stdout)
    
    def test_monorepo_vercel_config(self):
        """Monorepo vercel.json trips deploy gate."""
        self.commit_change(
            'apps/annahealth-landing/vercel.json',
            '{"builds": []}'
        )
        result = self.run_check_gates()
        self.assertEqual(result.returncode, 1)
        self.assertIn('deploy_infra', result.stdout)
    
    def test_backend_with_process_env(self):
        """Backend file with process.env trips auth gate via content scan."""
        self.commit_change(
            'apps/api/src/lib/db.ts',
            'const url = process.env.DATABASE_URL;'
        )
        result = self.run_check_gates()
        self.assertEqual(result.returncode, 1)
        self.assertIn('auth_secrets', result.stdout)
        self.assertIn('content-scan', result.stdout)
    
    def test_root_level_globals_css(self):
        """Root-level CSS file trips UI gate."""
        self.commit_change('globals.css', 'body { margin: 0; }')
        result = self.run_check_gates()
        self.assertEqual(result.returncode, 1)
        self.assertIn('ui_ux', result.stdout)
    
    def test_clean_backend_change(self):
        """Pure backend change without secrets passes."""
        self.commit_change(
            'lib/utils/format.ts',
            'export function format(x) { return x.toString(); }'
        )
        result = self.run_check_gates()
        self.assertEqual(result.returncode, 0, 
                        f'Expected 0, got {result.returncode}\nStdout: {result.stdout}\nStderr: {result.stderr}')
        self.assertIn('No gates touched', result.stdout)
    
    def test_custom_config_extends_defaults(self):
        """Custom config extends default gates."""
        # Go back to main to add config there, so it's available in all branches
        subprocess.run(['git', 'checkout', 'main'], cwd=self.repo, 
                      check=True, capture_output=True)
        
        config = {
            'auto_merge': False,
            'gates': {
                'ui_ux': ['**/custom-components/**']
            }
        }
        config_path = self.repo / '.f1' / 'gates.json'
        config_path.parent.mkdir(exist_ok=True)
        config_path.write_text(json.dumps(config))
        subprocess.run(['git', 'add', '.'], cwd=self.repo, check=True,
                      capture_output=True)
        subprocess.run(['git', 'commit', '-m', 'Add config'], cwd=self.repo,
                      check=True, capture_output=True)
        
        # Now create feature branch with config
        subprocess.run(['git', 'checkout', '-b', 'feature-config'], cwd=self.repo,
                      check=True, capture_output=True)
        
        # Both default and custom should match
        self.commit_change('components/Button.tsx', 'export function Button() {}')
        result = self.run_check_gates()
        self.assertEqual(result.returncode, 1)
        self.assertIn('ui_ux', result.stdout)
        
        # Custom path should also match
        subprocess.run(['git', 'checkout', 'main'], cwd=self.repo, 
                      check=True, capture_output=True)
        subprocess.run(['git', 'checkout', '-b', 'feature2'], cwd=self.repo,
                      check=True, capture_output=True)
        self.commit_change('custom-components/Widget.tsx', 'export function Widget() {}')
        result = self.run_check_gates()
        self.assertEqual(result.returncode, 1)
        self.assertIn('ui_ux', result.stdout)
    
    def test_broken_config_exits_2(self):
        """Invalid config exits with code 2."""
        config_path = self.repo / '.f1' / 'gates.json'
        config_path.parent.mkdir(exist_ok=True)
        config_path.write_text('invalid json{')
        
        self.commit_change('lib/util.ts', 'export const x = 1;')
        result = self.run_check_gates()
        self.assertEqual(result.returncode, 2)
        self.assertIn('ERROR', result.stderr)
    
    def test_merge_check_auto_merge_false(self):
        """--merge-check with auto_merge false exits non-zero."""
        config = {'auto_merge': False, 'gates': {}}
        config_path = self.repo / '.f1' / 'gates.json'
        config_path.parent.mkdir(exist_ok=True)
        config_path.write_text(json.dumps(config))
        
        self.commit_change('lib/util.ts', 'export const x = 1;')
        result = self.run_check_gates('--merge-check')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('auto_merge=false', result.stdout)
    
    def test_merge_check_with_gates(self):
        """--merge-check exits non-zero when gates touched."""
        config = {'auto_merge': True, 'gates': {}}
        config_path = self.repo / '.f1' / 'gates.json'
        config_path.parent.mkdir(exist_ok=True)
        config_path.write_text(json.dumps(config))
        
        self.commit_change('components/Button.tsx', 'export function Button() {}')
        result = self.run_check_gates('--merge-check')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Gates touched', result.stdout)
    
    def test_merge_check_passes(self):
        """--merge-check exits 0 when auto_merge true and no gates."""
        config = {'auto_merge': True, 'gates': {}}
        config_path = self.repo / '.f1' / 'gates.json'
        config_path.parent.mkdir(exist_ok=True)
        config_path.write_text(json.dumps(config))
        
        self.commit_change('lib/util.ts', 'export const x = 1;')
        result = self.run_check_gates('--merge-check')
        self.assertEqual(result.returncode, 0)
        self.assertIn('MERGE CHECK PASSED', result.stdout)
    
    def test_analytics_file_path(self):
        """Analytics file path trips data_egress."""
        self.commit_change(
            'apps/annahealth-landing/src/lib/analytics.ts',
            'export const analytics = {};'
        )
        result = self.run_check_gates()
        self.assertEqual(result.returncode, 1)
        self.assertIn('data_egress', result.stdout)
    
    def test_api_route_path(self):
        """API route path trips data_egress."""
        self.commit_change(
            'apps/annahealth-landing/src/app/api/usage-count/route.ts',
            'export async function GET() {}'
        )
        result = self.run_check_gates()
        self.assertEqual(result.returncode, 1)
        self.assertIn('data_egress', result.stdout)
    
    def test_posthog_capture_in_code(self):
        """posthog.capture call trips data_egress via content scan."""
        self.commit_change(
            'apps/annahealth-landing/src/lib/tracking.ts',
            'posthog.capture("event", { user: data });'
        )
        result = self.run_check_gates()
        self.assertEqual(result.returncode, 1)
        self.assertIn('data_egress', result.stdout)
        self.assertIn('content-scan', result.stdout)
    
    def test_fetch_external_url(self):
        """fetch with external URL trips data_egress."""
        self.commit_change(
            'apps/annahealth-landing/src/lib/api-client.ts',
            'const res = await fetch("https://api.external.com/endpoint");'
        )
        result = self.run_check_gates()
        self.assertEqual(result.returncode, 1)
        self.assertIn('data_egress', result.stdout)
        self.assertIn('content-scan', result.stdout)
    
    def test_openai_call(self):
        """openai.chat call trips data_egress."""
        self.commit_change(
            'apps/api/src/lib/ai.ts',
            'const completion = await openai.chat.completions.create({});'
        )
        result = self.run_check_gates()
        self.assertEqual(result.returncode, 1)
        self.assertIn('data_egress', result.stdout)
    
    def test_sitemap_file(self):
        """Sitemap file trips ui_ux."""
        self.commit_change(
            'apps/annahealth-landing/src/app/sitemap.ts',
            'export default function sitemap() { return []; }'
        )
        result = self.run_check_gates()
        self.assertEqual(result.returncode, 1)
        self.assertIn('ui_ux', result.stdout)
    
    def test_robots_file(self):
        """robots.txt trips ui_ux."""
        self.commit_change(
            'apps/annahealth-landing/public/robots.txt',
            'User-agent: *\nAllow: /'
        )
        result = self.run_check_gates()
        self.assertEqual(result.returncode, 1)
        self.assertIn('ui_ux', result.stdout)
    
    def test_opengraph_image(self):
        """opengraph-image file trips ui_ux."""
        self.commit_change(
            'apps/annahealth-landing/src/app/opengraph-image.tsx',
            'export default function Image() {}'
        )
        result = self.run_check_gates()
        self.assertEqual(result.returncode, 1)
        self.assertIn('ui_ux', result.stdout)
    
    def test_manifest_file(self):
        """manifest.json trips ui_ux."""
        self.commit_change(
            'apps/annahealth-landing/public/manifest.json',
            '{"name": "App"}'
        )
        result = self.run_check_gates()
        self.assertEqual(result.returncode, 1)
        self.assertIn('ui_ux', result.stdout)
    
    def test_generate_metadata_in_code(self):
        """generateMetadata function trips ui_ux via content scan."""
        self.commit_change(
            'apps/annahealth-landing/src/app/about/page.tsx',
            'export async function generateMetadata() { return { title: "About" }; }'
        )
        result = self.run_check_gates()
        self.assertEqual(result.returncode, 1)
        self.assertIn('ui_ux', result.stdout)


if __name__ == '__main__':
    unittest.main()
