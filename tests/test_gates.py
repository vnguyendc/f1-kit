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
from check_gates import check_gates, DEFAULT_GATES, load_gates_config


class GateCheckTests(unittest.TestCase):
    
    def test_ui_ux_gate_trips_on_component_change(self):
        """Component file change should trip ui_ux gate."""
        diff_files = ['app/components/UserProfile.tsx', 'lib/api/users.ts']
        result = check_gates(diff_files, DEFAULT_GATES)
        self.assertIn('ui_ux', result)
        self.assertIn('app/components/UserProfile.tsx', result['ui_ux'])
        self.assertNotIn('patient_data', result)
    
    def test_patient_data_gate_trips_on_patient_api(self):
        """Patient API change should trip patient_data gate."""
        diff_files = ['api/patients/create.ts', 'lib/db/schema.ts']
        result = check_gates(diff_files, DEFAULT_GATES)
        self.assertIn('patient_data', result)
        self.assertIn('api/patients/create.ts', result['patient_data'])
        self.assertNotIn('ui_ux', result)
    
    def test_auth_secrets_gate_trips_on_env_file(self):
        """Environment file change should trip auth_secrets gate."""
        diff_files = ['.env.local', 'lib/db/queries.ts']
        result = check_gates(diff_files, DEFAULT_GATES)
        self.assertIn('auth_secrets', result)
        self.assertIn('.env.local', result['auth_secrets'])
    
    def test_deploy_infra_gate_trips_on_ci_workflow(self):
        """CI workflow change should trip deploy_infra gate."""
        diff_files = ['.github/workflows/test.yml', 'package.json']
        result = check_gates(diff_files, DEFAULT_GATES)
        self.assertIn('deploy_infra', result)
        self.assertIn('.github/workflows/test.yml', result['deploy_infra'])
    
    def test_clean_backend_diff_passes(self):
        """Pure backend logic change should pass all gates."""
        diff_files = ['lib/utils/format.ts', 'lib/db/queries.ts', 'tests/utils.test.ts']
        result = check_gates(diff_files, DEFAULT_GATES)
        self.assertEqual(result, {})
    
    def test_declared_vs_actual_mismatch_fails_closed(self):
        """Declared gates not matching actual should fail closed."""
        diff_files = ['app/components/Button.tsx', 'lib/api/users.ts']
        # Declared empty, but actually touches ui_ux
        result = check_gates(diff_files, DEFAULT_GATES, declared_gates=[])
        self.assertTrue(result.get('mismatch'))
        self.assertIn('ui_ux', result['missing_in_declaration'])
    
    def test_extra_declared_gate_fails_closed(self):
        """Declaring gates not in diff should fail closed."""
        diff_files = ['lib/utils/format.ts']
        # Declared patient_data, but diff doesn't touch it
        result = check_gates(diff_files, DEFAULT_GATES, declared_gates=['patient_data'])
        self.assertTrue(result.get('mismatch'))
        self.assertIn('patient_data', result['declared_but_not_found'])
    
    def test_matching_declaration_passes(self):
        """Declared gates matching actual should pass check."""
        diff_files = ['app/components/Form.tsx']
        result = check_gates(diff_files, DEFAULT_GATES, declared_gates=['ui_ux'])
        self.assertFalse(result.get('mismatch'))
        self.assertIn('ui_ux', result)
    
    def test_missing_config_uses_defaults(self):
        """Missing gates.yml should use default patterns."""
        with tempfile.TemporaryDirectory() as temp:
            repo_root = Path(temp)
            config = load_gates_config(repo_root)
            self.assertEqual(config, DEFAULT_GATES)
    
    def test_custom_config_overrides_defaults(self):
        """Custom gates.yml should override defaults."""
        with tempfile.TemporaryDirectory() as temp:
            repo_root = Path(temp)
            config_dir = repo_root / '.f1'
            config_dir.mkdir()
            config_file = config_dir / 'gates.yml'
            config_file.write_text('''
gates:
  custom_gate:
    - 'custom/**/*'
''')
            config = load_gates_config(repo_root)
            self.assertIn('custom_gate', config)
            self.assertNotIn('ui_ux', config)
    
    def test_multiple_gates_on_same_file(self):
        """File can trip multiple gates."""
        # Auth middleware that also has UI concerns
        diff_files = ['middleware/auth.ts']
        result = check_gates(diff_files, DEFAULT_GATES)
        self.assertIn('auth_secrets', result)
    
    def test_gate_script_cli_no_gates(self):
        """CLI should exit 0 when no gates touched."""
        with tempfile.TemporaryDirectory() as temp:
            repo_root = Path(temp)
            subprocess.run(['git', 'init', '-b', 'main'], cwd=repo_root, check=True, 
                         capture_output=True)
            subprocess.run(['git', 'config', 'user.email', 'test@test.com'], 
                         cwd=repo_root, check=True, capture_output=True)
            subprocess.run(['git', 'config', 'user.name', 'Test'], 
                         cwd=repo_root, check=True, capture_output=True)
            
            # Create a backend file
            (repo_root / 'lib').mkdir()
            (repo_root / 'lib/utils.ts').write_text('export const util = 1;')
            subprocess.run(['git', 'add', '.'], cwd=repo_root, check=True,
                         capture_output=True)
            subprocess.run(['git', 'commit', '-m', 'Initial'], cwd=repo_root, 
                         check=True, capture_output=True)
            subprocess.run(['git', 'checkout', '-b', 'feature'], cwd=repo_root,
                         check=True, capture_output=True)
            
            (repo_root / 'lib/utils.ts').write_text('export const util = 2;')
            subprocess.run(['git', 'add', '.'], cwd=repo_root, check=True,
                         capture_output=True)
            subprocess.run(['git', 'commit', '-m', 'Update'], cwd=repo_root,
                         check=True, capture_output=True)
            
            result = subprocess.run([
                sys.executable, 
                str(ROOT / 'scripts/check_gates.py'),
                '--base', 'main',
                '--repo-root', str(repo_root)
            ], capture_output=True, text=True)
            
            self.assertEqual(result.returncode, 0, f"stdout: {result.stdout}\nstderr: {result.stderr}")
            self.assertIn('No gates touched', result.stdout)
    
    def test_gate_script_cli_with_gates(self):
        """CLI should exit 1 when gates touched."""
        with tempfile.TemporaryDirectory() as temp:
            repo_root = Path(temp)
            subprocess.run(['git', 'init', '-b', 'main'], cwd=repo_root, check=True,
                         capture_output=True)
            subprocess.run(['git', 'config', 'user.email', 'test@test.com'],
                         cwd=repo_root, check=True, capture_output=True)
            subprocess.run(['git', 'config', 'user.name', 'Test'],
                         cwd=repo_root, check=True, capture_output=True)
            
            # Create a component
            (repo_root / 'app').mkdir()
            (repo_root / 'app/page.tsx').write_text('export default function Page() {}')
            subprocess.run(['git', 'add', '.'], cwd=repo_root, check=True,
                         capture_output=True)
            subprocess.run(['git', 'commit', '-m', 'Initial'], cwd=repo_root,
                         check=True, capture_output=True)
            subprocess.run(['git', 'checkout', '-b', 'feature'], cwd=repo_root,
                         check=True, capture_output=True)
            
            (repo_root / 'app/page.tsx').write_text('export default function Page() { return <div>Hi</div>; }')
            subprocess.run(['git', 'add', '.'], cwd=repo_root, check=True,
                         capture_output=True)
            subprocess.run(['git', 'commit', '-m', 'Update UI'], cwd=repo_root,
                         check=True, capture_output=True)
            
            result = subprocess.run([
                sys.executable,
                str(ROOT / 'scripts/check_gates.py'),
                '--base', 'main',
                '--repo-root', str(repo_root)
            ], capture_output=True, text=True)
            
            self.assertEqual(result.returncode, 1, f"stdout: {result.stdout}\nstderr: {result.stderr}")
            self.assertIn('ui_ux', result.stdout)


if __name__ == '__main__':
    unittest.main()
