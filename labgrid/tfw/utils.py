import string
from contextlib import contextmanager
from random import random


@contextmanager
def _random_tmp_dir(shell):
    """Create a random directory in /tmp on the gateway and return the path to it."""
    dir_name = ''.join(random.choice(string.ascii_lowercase) for i in range(16))
    path = f"/tmp/{dir_name}"
    output, _, exit_code = shell.run(f"mkdir -p {path}")
    assert exit_code == 0, f"Failed to create directory {path}: {output}"
    yield path
    output, _, exit_code = shell.run(f"rm -rf {path}")


@contextmanager
def restore_file(shell, file_path):
    """Restore a file on the gateway from a backup."""
    with _random_tmp_dir(shell) as tmp_dir:
        backup_path = f"{tmp_dir}/{file_path.split('/')[-1]}"
        output, _, exit_code = shell.run(f"cp {file_path} {backup_path}")
        assert exit_code == 0, f"Failed to create backup of {file_path}: {output}"
        yield
        output, _, exit_code = shell.run(f"cp {backup_path} {file_path}")
        assert exit_code == 0, f"Failed to restore {file_path} from {backup_path}: {output}"


@contextmanager
def remove_or_touch_and_restore_empty_file(shell, file_path, touch=False):
    """Remove a file on the gateway and restore it after the test, if it was present before."""
    file_was_present = False
    _, _, exit_code = shell.run(f"test -f {file_path}")
    if exit_code == 0:
        file_was_present = True

    if touch:
        output, _, exit_code = shell.run(f"touch {file_path}")
        assert exit_code == 0, f"Failed to touch {file_path}: {output}"
    else:
        output, _, exit_code = shell.run(f"rm -f {file_path}")
        assert exit_code == 0, f"Failed to remove {file_path}: {output}"

    yield

    if not file_was_present:
        output, _, exit_code = shell.run(f"touch {file_path}")
        assert exit_code == 0, f"Failed to restore {file_path}: {output}"

@contextmanager
def set_and_restore_fw_env_var(shell, fw_env_var, value=""):
    """Set a U-Boot environment variable on the gateway and restore it after the test.
    Setting an empty value (default) will remove the variable."""
    previous_fw_env_var_value = ""
    output, _, exit_code = shell.run(f"fw_printenv -n {fw_env_var}")
    if exit_code == 0:
        previous_fw_env_var_value = output[0].strip()

    output, _, exit_code = shell.run(f"fw_setenv {fw_env_var} {value}")
    assert exit_code == 0, f"Failed to set {fw_env_var}: {output}"
    yield

    output, _, exit_code = shell.run(f"fw_setenv {fw_env_var} {previous_fw_env_var_value}")
    assert exit_code == 0, f"Failed to restore {fw_env_var}: {output}"
