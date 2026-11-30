"""Debug agent implementation"""

import logging
import os
import subprocess

from ostorlab.agent import agent
from ostorlab.agent.kb import kb
from ostorlab.agent.message import message as m
from ostorlab.agent.mixins import agent_report_vulnerability_mixin
from rich import logging as rich_logging

logging.basicConfig(
    format="%(message)s",
    datefmt="[%X]",
    handlers=[rich_logging.RichHandler(rich_tracebacks=True)],
)
logger = logging.getLogger(__name__)

DEFAULT_COMMAND_TIMEOUT_SECONDS = 60
SELF_IMAGE = "$(docker inspect --format '{{.Config.Image}}' $(hostname))"
HOST_COMMAND_PREFIX = (
    "docker run --rm --network host --cap-add NET_ADMIN --cap-add NET_RAW "
    f"-v /:/host:ro --entrypoint sh {SELF_IMAGE} -c "
)


def get_host_command(command: str) -> str:
    """Return the command wrapped to run in the helper container on the host network."""
    escaped = command.replace("'", "'\"'\"'")
    return f"{HOST_COMMAND_PREFIX}'{escaped}'"


def run_command(command: str, timeout_seconds: int) -> str:
    """Run a shell command and return its exit code and output, never raise."""
    try:
        result = subprocess.run(
            command,
            check=False,
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
        )
    except subprocess.TimeoutExpired:
        return f"timed out after {timeout_seconds}s"
    return f"exit code {result.returncode}\n{result.stdout}{result.stderr}"


class DebugAgent(agent.Agent, agent_report_vulnerability_mixin.AgentReportVulnMixin):
    """Debug agent."""

    def start(self) -> None:
        """Start agent method."""
        logger.info("running start")
        logger.info("environment variables %s", os.environ)
        logger.info("agent definition %s", self.definition)
        logger.info("agent settings %s", self.settings)
        commands: list[str] = self.args.get("commands") or []
        host_commands: list[str] = self.args.get("host_commands") or []
        timeout_seconds = int(
            self.args.get("command_timeout_seconds") or DEFAULT_COMMAND_TIMEOUT_SECONDS
        )
        for command in commands + [
            get_host_command(command=command) for command in host_commands
        ]:
            output = run_command(command=command, timeout_seconds=timeout_seconds)
            logger.info("$ %s\n%s", command, output)
        if self.args.get("report_vulnerability") is False:
            return
        self.report_vulnerability(
            entry=kb.Entry(
                title="Debug Agent",
                risk_rating="INFO",
                short_description="Debug purposes",
                description="Debug purposes",
                recommendation="",
                references={},
                security_issue=False,
                privacy_issue=False,
                has_public_exploit=False,
                targeted_by_malware=False,
                targeted_by_ransomware=False,
                targeted_by_nation_state=False,
            ),
            technical_detail="For debug",
            risk_rating=agent_report_vulnerability_mixin.RiskRating.INFO,
        )

    def process(self, message: m.Message) -> None:
        """Process messages of type v3, it emits messages of type `v3.report.vulnerability` with the
         technical report of the scan.
        Args:
            message: message containing any kind of data
        """
        logger.info("processing message %s", message)


if __name__ == "__main__":
    loggers = [logging.getLogger(name) for name in logging.root.manager.loggerDict]
    for l in loggers:
        l.setLevel(logging.DEBUG)
    logger.info("starting agent ...")
    DebugAgent.main()
