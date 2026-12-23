#!/usr/bin/env py.test-3

import os
import re
import pytest
from fixtures.programs import screen_text
from test_ngcpcfg_apply import create_change

PLAIN_ENV = {"HNAME": "sp1", "TIME_FORMAT": ""}


def run_progress(helpercli, log, script, env=PLAIN_ENV):
    out = helpercli("progress", str(log), "bash", "-c", script, env=env)
    return out, screen_text(out.stdout).splitlines()


@pytest.mark.mt_67007
def test_progress_stages(helpercli, tmp_path):
    log = tmp_path / "output.log"
    script = """
echo "==> Stage one"
echo "ngcpcfg-progress total 2"
echo "ngcpcfg-progress step"
echo "Generating /etc/a: OK"
echo "ngcpcfg-progress step"
echo "Generating /etc/b: OK"
echo "some ==> noise"
echo "==> Stage two"
echo "more noise"
"""
    out, lines = run_progress(helpercli, log, script)
    assert out.returncode == 0
    assert re.match(r"^==> Stage one: 2/2 \(\d+s\)$", lines[0])
    assert re.match(r"^==> Stage two \(\d+s\)$", lines[1])
    assert "noise" not in screen_text(out.stdout)
    assert "Generating" not in screen_text(out.stdout)
    assert "ngcpcfg-progress" not in screen_text(out.stdout)
    assert "ngcpcfg-progress" not in log.read_text()
    assert lines[-1] == (
        "Successfully executed 'bash' on 'sp1' (full output: {})".format(log)
    )
    assert len(log.read_text().splitlines()) == 6
    assert log.read_text().splitlines()[0] == "==> Stage one"
    assert log.read_text().splitlines()[-1] == "more noise"


@pytest.mark.mt_67007
def test_progress_messages(helpercli, tmp_path):
    log = tmp_path / "output.log"
    script = """
echo "==> Stage one"
echo "Warning: careful"
echo "Error: Cannot process template 'x':"
echo "  parse error"
echo "ngcpcfg-progress step"
echo "Generating /etc/a: OK"
echo "noise"
"""
    out, lines = run_progress(helpercli, log, script)
    assert out.returncode == 0
    assert lines[0] == "==> Stage one"
    assert lines[1] == "Warning: careful"
    assert lines[2] == "Error: Cannot process template 'x':"
    assert lines[3] == "  parse error"
    assert re.match(
        r"^==> Stage one: 1, 1 error, 1 warning \(\d+s\)$",
        lines[4],
    )
    assert "noise" not in screen_text(out.stdout)
    assert lines[-1].endswith(
        "with 1 error and 1 warning (full output: {})".format(log)
    )


@pytest.mark.mt_67007
def test_progress_failure(helpercli, tmp_path):
    log = tmp_path / "output.log"
    script = """
echo "==> Stage one"
echo "hidden one"
echo "Error: boom"
echo "hidden two"
exit 3
"""
    out, lines = run_progress(helpercli, log, script)
    assert out.returncode == 3
    assert lines[0] == "==> Stage one"
    assert lines[1:3] == ["Error: boom", "hidden two"]
    assert re.match(r"^==> Stage one: FAILED \(\d+s\)$", lines[3])
    assert "hidden one" not in screen_text(out.stdout)
    assert len(lines) == 5
    assert lines[-1] == (
        "Error: Failed to call action 'bash' on 'sp1' "
        "(full output: {})".format(log)
    )


@pytest.mark.mt_67007
def test_progress_services(helpercli, tmp_path):
    log = tmp_path / "output.log"
    script = """
echo "==> Restarting services"
echo "The following services will restart:"
echo "  kamailio-proxy"
echo "  sems-b2b"
echo "The following services will reload:"
echo "  nginx"
echo "ngcpcfg-progress services restart kamailio-proxy sems-b2b"
echo "ngcpcfg-progress services reload nginx"
echo "restart output"
"""
    out, lines = run_progress(helpercli, log, script)
    assert out.returncode == 0
    assert lines[0] == "==> Restarting services"
    assert lines[1:3] == [
        "Restarting: kamailio-proxy, sems-b2b",
        "Reloading: nginx",
    ]
    assert re.match(r"^==> Restarting services \(\d+s\)$", lines[3])
    assert "The following services" not in screen_text(out.stdout)
    assert "restart output" not in screen_text(out.stdout)


@pytest.mark.mt_67007
def test_progress_services_wrapped(helpercli, tmp_path):
    log = tmp_path / "output.log"
    script = """
echo "==> Restarting services"
echo "ngcpcfg-progress services restart kamailio-proxy sems-b2b \\
prometheus-nginx-exporter grafana-server nginx"
"""
    env = dict(PLAIN_ENV, COLUMNS="60")
    out, lines = run_progress(helpercli, log, script, env=env)
    assert out.returncode == 0
    assert lines[1:4] == [
        "Restarting: kamailio-proxy, sems-b2b,",
        "            prometheus-nginx-exporter, grafana-server,",
        "            nginx",
    ]


@pytest.mark.mt_67007
def test_progress_no_services(helpercli, tmp_path):
    log = tmp_path / "output.log"
    script = """
echo "==> Restarting services"
echo "noise"
echo "==> Stage two"
"""
    out, lines = run_progress(helpercli, log, script)
    assert out.returncode == 0
    assert re.match(r"^==> Restarting services: none \(\d+s\)$", lines[0])
    assert re.match(r"^==> Stage two \(\d+s\)$", lines[1])


@pytest.mark.mt_67007
def test_progress_service_after_message(helpercli, tmp_path):
    log = tmp_path / "output.log"
    script = """
echo "==> Restarting services"
echo "Error: failed to restart:"
echo "  kamailio-proxy"
"""
    out, lines = run_progress(helpercli, log, script)
    assert "  kamailio-proxy" in lines
    assert any(
        re.match(r"^==> Restarting services: none, 1 error \(\d+s\)$", line)
        for line in lines
    )
    assert not any(line.startswith("Restarting:") for line in lines)


@pytest.mark.mt_67007
def test_progress_services_failure(helpercli, tmp_path):
    log = tmp_path / "output.log"
    script = """
echo "==> Restarting services"
echo "ngcpcfg-progress services restart kamailio-proxy sems-b2b"
echo "ngcpcfg-progress services reload nginx"
exit 1
"""
    out, lines = run_progress(helpercli, log, script)
    assert out.returncode == 1
    assert lines[0] == "==> Restarting services"
    assert lines[1:3] == [
        "Restarting: kamailio-proxy, sems-b2b",
        "Reloading: nginx",
    ]
    assert re.match(r"^==> Restarting services: FAILED \(\d+s\)$", lines[3])
    assert lines[4] == (
        "Error: Failed to call action 'bash' on 'sp1' "
        "(full output: {})".format(log)
    )


@pytest.mark.mt_67007
def test_progress_no_stage(helpercli, tmp_path):
    log = tmp_path / "output.log"
    script = """
echo "Error: Uncommitted configuration files found"
echo "Please provide commit message"
exit 1
"""
    out, lines = run_progress(helpercli, log, script)
    assert out.returncode == 1
    assert "==>" not in out.stdout
    assert lines[:2] == [
        "Error: Uncommitted configuration files found",
        "Please provide commit message",
    ]
    assert len(lines) == 3


@pytest.mark.mt_67007
def test_progress_prefix(helpercli, tmp_path):
    log = tmp_path / "output.log"
    script = 'echo "2026-12-11 17:50:27 sp1: ==> Stage one"'
    env = {"HNAME": "sp1", "TIME_FORMAT": "+%F %T"}
    out, lines = run_progress(helpercli, log, script, env=env)
    assert re.match(
        r"^2026-12-11 17:50:27 sp1: ==> Stage one \(\d+s\)$", lines[0]
    )
    assert re.match(
        r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d sp1: Successfully executed 'bash'",
        lines[-1],
    )


@pytest.mark.mt_67007
def test_progress_signal(helpercli, tmp_path):
    log = tmp_path / "output.log"
    script = 'echo "==> Stage one"; kill -TERM $$'
    out, lines = run_progress(helpercli, log, script)
    # -15 when run directly as root, 143 when run under fakeroot
    assert out.returncode in (-15, 143)


@pytest.mark.mt_67007
def test_build_compact(ngcpcfgcli_tty):
    out = ngcpcfgcli_tty(
        "build", env={"TEMPLATE_POOL_BASE": "fixtures/apply_templates"}
    )
    assert out.returncode == 0
    assert re.search(r"==> Checking configuration \(\d+s\)", out.stdout)
    assert re.search(
        r"==> Building configuration files: 1/1 \(\d+s\)", out.stdout
    )
    assert "Generating" not in out.stdout
    assert re.search(
        r"Successfully executed 'build' on 'sp1' \(full output: ", out.stdout
    )
    log = out.env["NGCPCFG_OUTPUT_LOG"]
    with open(log) as file:
        content = file.read()
    assert re.search(r"Generating .+/etc/fake.txt: OK", content)
    assert "ngcpcfg-progress" not in content
    assert oct(os.stat(log).st_mode & 0o777) == "0o640"


@pytest.mark.mt_67007
def test_build_verbose_tty(ngcpcfgcli_tty):
    out = ngcpcfgcli_tty(
        "--verbose",
        "build",
        env={"TEMPLATE_POOL_BASE": "fixtures/apply_templates"},
    )
    assert out.returncode == 0
    assert re.search(r"Generating .+/etc/fake.txt: OK", out.stdout)
    assert "ngcpcfg-progress" not in out.stdout
    assert "full output:" not in out.stdout


@pytest.mark.mt_67007
def test_build_dumb_terminal(ngcpcfgcli_tty):
    out = ngcpcfgcli_tty(
        "build",
        env={
            "TEMPLATE_POOL_BASE": "fixtures/apply_templates",
            "TERM": "dumb",
        },
    )
    assert out.returncode == 0
    assert re.search(r"Generating .+/etc/fake.txt: OK", out.stdout)


@pytest.mark.mt_67007
def test_build_compact_bad_syntax(ngcpcfgcli_tty):
    out = ngcpcfgcli_tty(
        "build",
        "--ignore-branch-check",
        "/etc/bad-syntax.txt",
        env={"NGCPCFG": "fixtures/ngcpcfg_carrier.cfg"},
    )
    assert out.returncode != 0
    assert re.search(
        r"Error: Cannot process template '.*etc/bad-syntax.txt.tt2':",
        out.stdout,
    )
    assert re.search(
        r"file error - parse error - input file handle line 1: "
        "unexpected end of directive",
        out.stdout,
    )
    assert re.search(
        r"==> Building configuration files: 0/1, FAILED \(\d+s\)",
        out.stdout,
    )
    assert "Hidden output" not in out.stdout
    assert re.search(
        r"Error: Failed to call action 'build' on 'sp1'", out.stdout
    )


@pytest.mark.mt_67007
def test_apply_compact(ngcpcfg, ngcpcfgcli_tty):
    env, cfg = ngcpcfg(
        {
            "TEMPLATE_POOL_BASE": "fixtures/apply_templates",
            "DEBUG": "",
            "TERM": "xterm",
        }
    )
    create_change(env["NGCPCTL_MAIN"].joinpath("hello.yml"), "whatever: yes")
    out = ngcpcfgcli_tty("apply", "whatever commit message", env=env)
    assert out.returncode == 0
    assert "Generating" not in out.stdout

    lines = screen_text(out.stdout).splitlines()
    header = re.match(
        r"^.* sp1: ==== ngcpcfg\[(\d+)\] "
        r"apply 'whatever commit message' ====$",
        lines[0],
    )
    assert header
    footer = (
        r"^.* sp1: ==== ngcpcfg\[{}\] apply 'whatever commit message': "
        r"exit 0 \(\d+s\) ====$".format(header.group(1))
    )
    assert re.match(footer, lines[-2])
    assert "Successfully executed 'apply'" in lines[-1]
    with open(out.env["NGCPCFG_OUTPUT_LOG"]) as file:
        log = file.read().splitlines()
    assert log[0] == lines[0]
    assert re.match(footer, log[-1])

    stages = [
        "Checking configuration",
        "Building configuration files: 1/1",
        "Running service actions",
        "Restarting services: none",
        "Synchronising service states",
        "Committing changes",
    ]
    position = 0
    for stage in stages:
        match = re.compile(re.escape(stage)).search(out.stdout, position)
        assert match, "stage '{}' not found in order".format(stage)
        position = match.end()


@pytest.mark.mt_67007
def test_apply_compact_services(ngcpcfg, ngcpcfgcli_tty):
    queue = (
        "The following services will restart:\\n"
        "  kamailio-proxy\\n"
        "  sems-b2b\\n"
        "The following services will reload:\\n"
        "  nginx\\n"
    )
    env, cfg = ngcpcfg(
        {
            "TEMPLATE_POOL_BASE": "fixtures/apply_templates",
            "DEBUG": "",
            "TERM": "xterm",
            "FAKE_SERVICE_QUEUE": queue,
        }
    )
    create_change(env["NGCPCTL_MAIN"].joinpath("hello.yml"), "whatever: yes")
    out = ngcpcfgcli_tty("apply", "whatever commit message", env=env)
    assert out.returncode == 0
    screen = screen_text(out.stdout)
    assert re.search(
        r"sp1: ==> Restarting services\n"
        r".*sp1: Restarting: kamailio-proxy, sems-b2b\n"
        r".*sp1: Reloading: nginx\n"
        r".*sp1: ==> Restarting services \(\d+s\)\n",
        screen,
    )
    assert "The following services" not in screen
    assert "ngcpcfg-progress" not in out.stdout


@pytest.mark.mt_67007
def test_progress_failed_restarts(helpercli, tmp_path):
    log = tmp_path / "output.log"
    script = """
echo "==> Restarting services"
echo "ngcpcfg-progress services restart grafana kamailio-proxy sems-b2b"
echo "Job for grafana-server.service failed because the control process \\
exited with error code."
echo "See \\"systemctl status grafana-server.service\\" for details."
echo " Job for kamailio-proxy.service failed because the control process \\
exited with error code."
echo "==> Synchronising service states"
echo "Job for grafana-server.service failed because the control process \\
exited with error code."
echo "noise"
exit 1
"""
    out, lines = run_progress(helpercli, log, script)
    assert out.returncode == 1
    assert lines[0] == "==> Restarting services"
    assert lines[1] == "Restarting: grafana, kamailio-proxy, sems-b2b"
    assert lines[2].startswith("Job for grafana-server.service failed")
    assert lines[3].startswith("Job for kamailio-proxy.service failed")
    assert re.match(r"^==> Restarting services: 2 errors \(\d+s\)$", lines[4])
    assert re.match(
        r"^==> Synchronising service states: FAILED \(\d+s\)$", lines[5]
    )
    assert lines[6].startswith("Error: Failed to call action 'bash'")
    assert len(lines) == 7


@pytest.mark.mt_67007
def test_progress_details_limit(helpercli, tmp_path):
    log = tmp_path / "output.log"
    script = """
echo "==> Stage one"
echo "Error: Invalid schema detected"
for i in $(seq 1 12); do echo "detail $i"; done
"""
    out, lines = run_progress(helpercli, log, script)
    assert "detail 10" in lines
    assert "detail 11" not in lines


@pytest.mark.mt_67007
def test_progress_details_end(helpercli, tmp_path):
    log = tmp_path / "output.log"
    script = """
echo "==> Stage one"
echo "Warning: careful"
echo "detail line"
echo "ngcpcfg-progress step"
echo "Executing action for /etc/foo"
echo "action output"
"""
    out, lines = run_progress(helpercli, log, script)
    assert "detail line" in lines
    assert "action output" not in lines

@pytest.mark.mt_67007
def test_progress_failure_without_message(helpercli, tmp_path):
    log = tmp_path / "output.log"
    script = """
echo "==> Stage one"
for i in $(seq 1 4); do echo "line $i"; done
exit 1
"""
    out, lines = run_progress(helpercli, log, script)
    assert out.returncode == 1
    assert re.match(r"^==> Stage one: FAILED \(\d+s\)$", lines[0])
    assert lines[1:4] == ["line 2", "line 3", "line 4"]
    assert lines[4].startswith("Error: Failed to call action 'bash'")


@pytest.mark.mt_67007
def test_progress_failure_after_warning(helpercli, tmp_path):
    log = tmp_path / "output.log"
    script = """
echo "==> Stage one"
echo "Warning: careful"
echo "ngcpcfg-progress step"
echo "Generating /etc/foo: OK"
echo "hidden line"
exit 1
"""
    out, lines = run_progress(helpercli, log, script)
    assert out.returncode == 1
    assert "hidden line" not in lines
    assert re.match(
        r"^==> Stage one: 1, 1 warning, FAILED \(\d+s\)$", lines[2]
    )
    assert lines[3].startswith("Error: Failed to call action 'bash'")
    assert len(lines) == 4
