import unittest
from unittest.mock import patch, MagicMock
import os
import sys

# Add parent directory to path to import modules
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from services.k8s_service import K8sService

class TestK8sService(unittest.TestCase):
    def setUp(self):
        self.service = K8sService(mock_mode=False)

    @patch("subprocess.run")
    def test_provision_store_local(self, mock_run):
        # Setup mock
        mock_run.return_value.stdout = "Success"
        
        # Call method
        self.service.provision_store("test-release", "test-ns", "test.local", env="local")
        
        # Verify helm command arguments
        # The calls are:
        # 1. create namespace (check=False)
        # 2. helm upgrade ... contains values-local.yaml
        
        # Filter for helm call
        helm_call = None
        for call in mock_run.call_args_list:
            args = call[0][0]
            if args[0] == "helm":
                helm_call = args
                break
        
        self.assertIsNotNone(helm_call)
        # Check if values-local.yaml is in the command
        self.assertTrue(any("values-local.yaml" in arg for arg in helm_call))

    @patch("subprocess.run")
    def test_provision_store_prod(self, mock_run):
        # Setup mock
        mock_run.return_value.stdout = "Success"
        
        # Call method
        self.service.provision_store("test-release", "test-ns", "test.local", env="prod")
        
        # Verify helm command arguments
        helm_call = None
        for call in mock_run.call_args_list:
            args = call[0][0]
            if args[0] == "helm":
                helm_call = args
                break
        
        self.assertIsNotNone(helm_call)
        # Check if values-prod.yaml is in the command
        self.assertTrue(any("values-prod.yaml" in arg for arg in helm_call))

    @patch("subprocess.run")
    def test_provision_store_no_kubectl_quota(self, mock_run):
        mock_run.return_value.stdout = "Success"
        self.service.provision_store("test-release", "test-ns", "test.local", env="local")
        for call in mock_run.call_args_list:
            args = call[0][0]
            if "quota" in str(args):
                self.fail("kubectl quota command should not be present; managed by Helm")

if __name__ == "__main__":
    unittest.main()
