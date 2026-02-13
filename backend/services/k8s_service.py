import subprocess
import os
import uuid
import json
import logging
from typing import Optional

logger = logging.getLogger("orchestrator")

class K8sService:
    def __init__(self, mock_mode: bool = False):
        self.mock_mode = mock_mode

    def _run_command(self, cmd: list) -> str:
        if self.mock_mode:
            logger.info(f"[MOCK] Executing: {' '.join(cmd)}")
            return ""

        try:
            result = subprocess.run(cmd, capture_output=True, text=True, check=True)
            return result.stdout.strip()
        except subprocess.CalledProcessError as e:
            logger.error(f"Command failed: {e.cmd}. stderr: {e.stderr}")
            raise e

    def provision_store(self, release_name: str, namespace: str, domain: str, env: str = "local") -> None:
        """Runs helm install"""
        if self.mock_mode:
            logger.info(f"[MOCK] Provisioning {release_name} in {namespace}")
            return

        # Create Namespace
        subprocess.run(["kubectl", "create", "namespace", namespace], check=False)

        # Helm Install (chart includes ResourceQuota and LimitRange)
        chart_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../charts/medusa-store"))

        # Determine values file
        values_file = f"values-{env}.yaml"
        values_path = os.path.join(chart_path, values_file)

        cmd = [
            "helm", "upgrade", "--install", release_name, chart_path,
            "--namespace", namespace,
            "-f", values_path,
            "--set", f"ingress.hosts[0].host={domain}",
            "--set", f"medusa.env.JWT_SECRET={uuid.uuid4()}",
            "--set", f"medusa.env.COOKIE_SECRET={uuid.uuid4()}",
            "--set", f"postgres.auth.password={uuid.uuid4()}",
            "--wait", "--timeout", "10m"
        ]

        logger.info(f"Provisioning {release_name} with domain {domain}...")
        self._run_command(cmd)

    def delete_store(self, release_name: str, namespace: str) -> None:
        """Runs helm uninstall and deletes namespace"""
        if self.mock_mode:
            logger.info(f"[MOCK] Deleting {release_name} from {namespace}")
            return

        try:
            self._run_command(["helm", "uninstall", release_name, "--namespace", namespace])
        except Exception as e:
            logger.warning(f"Helm uninstall failed (may already be gone): {e}")

        try:
            self._run_command(["kubectl", "delete", "namespace", namespace])
        except Exception as e:
            logger.error(f"Namespace delete failed: {e}")

    def check_status(self, namespace: str, release_name: str) -> str:
        """
        Checks real status of pods in namespace.
        Returns: Provisioning | Ready | Failed
        """
        if self.mock_mode:
            import random
            return "Ready" if random.random() > 0.1 else "Provisioning"

        try:
            cmd = ["kubectl", "get", "pods", "-n", namespace, "-o", "json"]
            output = self._run_command(cmd)
            pods = json.loads(output)

            items = pods.get('items', [])
            if not items:
                return "Provisioning"

            all_ready = True
            for pod in items:
                status = pod.get('status', {}).get('phase', '')
                if status == 'Failed' or status == 'Unknown':
                    return "Failed"

                conditions = pod.get('status', {}).get('conditions', [])
                is_ready = False
                for cond in conditions:
                    if cond['type'] == 'Ready' and cond['status'] == 'True':
                        is_ready = True
                        break

                if not is_ready:
                    all_ready = False

            return "Ready" if all_ready else "Provisioning"

        except Exception as e:
            logger.error(f"Error checking status: {e}")
            return "Failed"

    def get_helm_history(self, release_name: str, namespace: str) -> str:
        """Get helm release history as JSON"""
        if self.mock_mode:
            return "[]"
        try:
            cmd = ["helm", "history", release_name, "--namespace", namespace, "-o", "json"]
            return self._run_command(cmd)
        except Exception as e:
            logger.error(f"Failed to get helm history: {e}")
            return "[]"

    def rollback_store(self, release_name: str, namespace: str, revision: int) -> str:
        """Rollback helm release to a specific revision"""
        if self.mock_mode:
            logger.info(f"[MOCK] Rolling back {release_name} to revision {revision}")
            return ""
        cmd = ["helm", "rollback", release_name, str(revision), "--namespace", namespace]
        return self._run_command(cmd)
