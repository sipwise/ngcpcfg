#!/usr/bin/env py.test-3

import fcntl
import os
import pytest
import re
from fixtures.fs import check_output


@pytest.mark.cmdline
def test_ngcpcfgcfg_ok(ngcpcfgcli):
    out = ngcpcfgcli()
    assert (
        "For further usage information and options "
        "see the ngcpcfg(8) man page" in out.stderr
    )
    assert out.returncode == 1


@pytest.mark.cmdline
def test_ngcpcfgcfg_ko(ngcpcfgcli):
    out = ngcpcfgcli(env={"NGCPCFG": "/doesnotexist"})
    assert (
        "Error: Could not read configuration file "
        "/etc/ngcp-ngcpcfg/ngcpcfg.cfg. Exiting." in out.stderr
    )
    assert out.returncode == 1


@pytest.mark.mt_16391
def test_simple_build_template_ok(ngcpcfgcli):
    out = ngcpcfgcli("build", "/etc/apt/apt.conf.d/71_no_recommended")
    assert out.returncode == 0
    regex = re.compile(
        r"Generating "
        + str(out.env["OUTPUT_DIRECTORY"])
        + r"/etc/apt/apt.conf.d/71_no_recommended: OK"
    )
    assert re.search(regex, out.stdout)


@pytest.mark.build
def test_simple_build_template_no_ha_no_carrier(ngcpcfgcli):
    out = ngcpcfgcli("build", "/etc/config_variants")
    assert out.returncode == 0
    regex = re.compile(
        r"Generating "
        + str(out.env["OUTPUT_DIRECTORY"])
        + r"/etc/config_variants: OK"
    )
    assert re.search(regex, out.stdout)
    output_file = os.path.join(
        out.env["OUTPUT_DIRECTORY"], "etc/config_variants"
    )
    test_file = "fixtures/output/config_variants"
    check_output(output_file, test_file)


@pytest.mark.build
def test_simple_build_template_pro(ngcpcfgcli):
    out = ngcpcfgcli(
        "build",
        "/etc/config_variants",
        env={
            "NGCPCFG": "fixtures/ngcpcfg_pro.cfg",
        },
    )
    assert out.returncode == 0
    regex = re.compile(
        r"Generating "
        + str(out.env["OUTPUT_DIRECTORY"])
        + r"/etc/config_variants: OK"
    )
    assert re.search(regex, out.stdout)
    output_file = os.path.join(
        out.env["OUTPUT_DIRECTORY"], "etc/config_variants"
    )
    test_file = "fixtures/output/config_variants_pro"
    check_output(output_file, test_file)


@pytest.mark.mt_67007
def test_build_stage_lines(ngcpcfgcli):
    out = ngcpcfgcli(
        "build", env={"TEMPLATE_POOL_BASE": "fixtures/apply_templates"}
    )
    assert out.returncode == 0
    assert re.search(r"==> Checking configuration\n", out.stdout)
    assert re.search(r"==> Building configuration files\n", out.stdout)
    assert re.search(r"==== ngcpcfg\[\d+\] build ====\n", out.stdout)
    assert re.search(
        r"==== ngcpcfg\[\d+\] build: exit 0 \(\d+s\) ====\n", out.stdout
    )


@pytest.mark.tt_17401
def test_fail_on_existing_dir_matching_output_filename(ngcpcfg, ngcpcfgcli):
    output = "/etc/apt/apt.conf.d/71_no_recommended"
    env, cfg = ngcpcfg()
    output_dir = env["OUTPUT_DIRECTORY"] / output[1:]
    output_dir.mkdir(parents=True)
    out = ngcpcfgcli(
        "build",
        output,
        env=env,
    )
    regex = re.compile(
        "Error: Generating file .*"
        + output
        + r" not possible, it\'s an existing directory."
    )
    assert re.search(regex, out.stderr)
    assert out.returncode == 1


@pytest.mark.mt_67008
def test_summary_only_build(ngcpcfgcli, tmp_path):
    (tmp_path / "output.log").write_text("previous run\n")
    out = ngcpcfgcli(
        "--summary-only",
        "build",
        env={
            "TEMPLATE_POOL_BASE": "fixtures/apply_templates",
            "NGCPCFG_OUTPUT_LOG": str(tmp_path / "output.log"),
        },
    )
    assert out.returncode == 0
    assert "Successfully executed 'build'" in out.stdout
    assert "Generating" not in out.stdout
    output_log = (tmp_path / "output.log").read_text()
    assert output_log.startswith("previous run\n")
    assert "====" not in out.stdout
    header = re.search(
        r"==== ngcpcfg\[(\d+)\] --summary-only build ====\n", output_log
    )
    assert header
    footer = (
        r"==== ngcpcfg\[{}\] --summary-only build: "
        r"exit 0 \(\d+s\) ====\n$"
    )
    assert re.search(footer.format(header.group(1)), output_log)
    assert re.search(r"Generating .+/etc/fake.txt: OK", output_log)
    output_file = os.path.join(out.env["OUTPUT_DIRECTORY"], "etc/fake.txt")
    assert os.path.exists(output_file)


@pytest.mark.mt_67007
def test_summary_only_get_keeps_output_log(ngcpcfgcli, tmp_path):
    output_log = tmp_path / "output.log"
    output_log.write_text("build output\n")
    out = ngcpcfgcli(
        "--summary-only",
        "get",
        "database.dbhost",
        env={"NGCPCFG_OUTPUT_LOG": str(output_log)},
    )
    assert out.returncode == 0
    assert output_log.read_text() == "build output\n"


BUILD_ENV = {"TEMPLATE_POOL_BASE": "fixtures/apply_templates"}


def hold_lock(run_dir, running):
    lock = open(run_dir / "ngcpcfg.lock", "w")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    lock.write(running + "\n")
    lock.flush()
    return lock


@pytest.mark.mt_67101
def test_lock_rejects_second_run(ngcpcfgcli, tmp_path):
    with hold_lock(tmp_path, "ngcpcfg[1234] apply foo"):
        out = ngcpcfgcli("build", env={**BUILD_ENV, "RUN_DIR": str(tmp_path)})
    assert out.returncode == 1
    assert (
        "Error: ngcpcfg[1234] apply foo is already running on 'sp1'"
        in out.stderr
    )
    assert "Generating" not in out.stdout


@pytest.mark.mt_67101
def test_lock_skipped_for_nested_run(ngcpcfgcli, tmp_path):
    env = {**BUILD_ENV, "RUN_DIR": str(tmp_path), "NGCPCFG_LOCKED": "1"}
    with hold_lock(tmp_path, "ngcpcfg[1234] apply foo"):
        out = ngcpcfgcli("build", env=env)
    assert out.returncode == 0


@pytest.mark.mt_67101
def test_lock_not_used_by_get(ngcpcfgcli, tmp_path):
    with hold_lock(tmp_path, "ngcpcfg[1234] apply foo"):
        out = ngcpcfgcli(
            "get", "database.dbhost", env={"RUN_DIR": str(tmp_path)}
        )
    assert out.returncode == 0


@pytest.mark.mt_67101
def test_lock_released_after_run(ngcpcfgcli, tmp_path):
    out = ngcpcfgcli("build", env={**BUILD_ENV, "RUN_DIR": str(tmp_path)})
    assert out.returncode == 0
    lock_file = tmp_path / "ngcpcfg.lock"
    assert re.match(r"^ngcpcfg\[\d+\] build\n$", lock_file.read_text())
    with hold_lock(tmp_path, "ngcpcfg[1234] apply foo"):
        pass
