"""Unittests for the commands of the debug agent."""

import json
import subprocess

from ostorlab.agent import definitions as agent_definitions
from ostorlab.runtimes import definitions as runtime_definitions
from ostorlab.utils import definitions as utils_definitions
from pytest_mock import plugin

from agent import debug_agent


def testDebugAgent_whenCommandsAreGiven_shouldRunThemAndLogTheirOutput(
    mocker: plugin.MockerFixture,
) -> None:
    """Each command runs in the agent container with the given timeout and is logged."""
    definition = agent_definitions.AgentDefinition(
        name="debug", out_selectors=["v3.report.vulnerability"]
    )
    settings = runtime_definitions.AgentSettings(
        key="agent/ostorlab/debug",
        args=[
            utils_definitions.Arg(
                name="commands",
                type="array",
                value=json.dumps(["ip route", "cat /etc/resolv.conf"]).encode(),
            ),
            utils_definitions.Arg(
                name="command_timeout_seconds",
                type="number",
                value=json.dumps(1200).encode(),
            ),
        ],
    )
    mocker.patch("ostorlab.agent.mixins.agent_healthcheck_mixin.HealthcheckWebThread")
    test_agent = debug_agent.DebugAgent(definition, settings)
    run_mock = mocker.patch(
        "subprocess.run",
        return_value=subprocess.CompletedProcess(
            args="ip route", returncode=0, stdout="default via 10.0.0.1\n", stderr=""
        ),
    )
    logger_mock = mocker.patch("logging.Logger.info")
    mocker.patch("agent.debug_agent.DebugAgent.report_vulnerability")

    test_agent.start()

    assert [run_call.args[0] for run_call in run_mock.call_args_list] == [
        "ip route",
        "cat /etc/resolv.conf",
    ]
    assert all(
        run_call.kwargs["timeout"] == 1200 and run_call.kwargs["shell"] is True
        for run_call in run_mock.call_args_list
    )
    logger_mock.assert_any_call(
        "$ %s\n%s", "ip route", "exit code 0\ndefault via 10.0.0.1\n"
    )


def testDebugAgent_whenHostCommandsAreGiven_shouldRunThemInAHelperContainerOnTheHostNetwork(
    mocker: plugin.MockerFixture,
) -> None:
    """Host commands run in the image of the agent on the host network, quotes kept."""
    definition = agent_definitions.AgentDefinition(
        name="debug", out_selectors=["v3.report.vulnerability"]
    )
    settings = runtime_definitions.AgentSettings(
        key="agent/ostorlab/debug",
        args=[
            utils_definitions.Arg(
                name="host_commands",
                type="array",
                value=json.dumps(["grep -v 'psk' /host/etc/netplan/*.yaml"]).encode(),
            ),
        ],
    )
    mocker.patch("ostorlab.agent.mixins.agent_healthcheck_mixin.HealthcheckWebThread")
    test_agent = debug_agent.DebugAgent(definition, settings)
    run_mock = mocker.patch(
        "subprocess.run",
        return_value=subprocess.CompletedProcess(
            args="", returncode=0, stdout="", stderr=""
        ),
    )
    mocker.patch("agent.debug_agent.DebugAgent.report_vulnerability")

    test_agent.start()

    run_mock.assert_called_once()
    assert run_mock.call_args.args[0] == (
        "docker run --rm --network host --cap-add NET_ADMIN --cap-add NET_RAW "
        "-v /:/host:ro --entrypoint sh "
        "$(docker inspect --format '{{.Config.Image}}' $(hostname)) -c "
        "'grep -v '\"'\"'psk'\"'\"' /host/etc/netplan/*.yaml'"
    )
    assert run_mock.call_args.kwargs["timeout"] == 60


def testDebugAgent_whenReportVulnerabilityIsFalse_shouldNotReportTheFinding(
    mocker: plugin.MockerFixture,
) -> None:
    """The scan gets no Debug Agent finding when the argument turns it off."""
    definition = agent_definitions.AgentDefinition(
        name="debug", out_selectors=["v3.report.vulnerability"]
    )
    settings = runtime_definitions.AgentSettings(
        key="agent/ostorlab/debug",
        args=[
            utils_definitions.Arg(
                name="report_vulnerability",
                type="boolean",
                value=json.dumps(False).encode(),
            ),
        ],
    )
    mocker.patch("ostorlab.agent.mixins.agent_healthcheck_mixin.HealthcheckWebThread")
    test_agent = debug_agent.DebugAgent(definition, settings)
    report_mock = mocker.patch("agent.debug_agent.DebugAgent.report_vulnerability")

    test_agent.start()

    report_mock.assert_not_called()


def testDebugAgent_whenNoArgumentIsGiven_shouldRunNothingAndReportTheFinding(
    mocker: plugin.MockerFixture,
) -> None:
    """Without arguments the agent behaves as before: no command, one finding."""
    definition = agent_definitions.AgentDefinition(
        name="debug", out_selectors=["v3.report.vulnerability"]
    )
    settings = runtime_definitions.AgentSettings(key="agent/ostorlab/debug")
    mocker.patch("ostorlab.agent.mixins.agent_healthcheck_mixin.HealthcheckWebThread")
    test_agent = debug_agent.DebugAgent(definition, settings)
    run_mock = mocker.patch("subprocess.run")
    report_mock = mocker.patch("agent.debug_agent.DebugAgent.report_vulnerability")

    test_agent.start()

    run_mock.assert_not_called()
    report_mock.assert_called_once()
    assert report_mock.call_args.kwargs["entry"].title == "Debug Agent"


def testRunCommand_whenTheCommandFails_shouldReturnItsExitCodeAndErrorOutput() -> None:
    """A failing command does not raise, its exit code and stderr are returned."""
    output = debug_agent.run_command(
        command="echo out; echo err >&2; exit 3", timeout_seconds=10
    )

    assert output == "exit code 3\nout\nerr\n"


def testRunCommand_whenTheCommandTimesOut_shouldReturnATimeoutMessage() -> None:
    """A command running past its timeout is stopped and does not raise."""
    output = debug_agent.run_command(command="sleep 5", timeout_seconds=1)

    assert output == "timed out after 1s"
