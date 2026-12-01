# Labgrid SSH test design

## Intent

`test_gateway_ssh_access` must prove that SSH works on the gateway. The test
must use labgrid's SSH driver, not the serial shell. The test code must work
on a direct route and on a remote client.

## Goals

- The test connects to the gateway over SSH with `SSHDriver`.
- The IP address comes from the gateway at runtime. It is not in the `--lg-env` file.
- The same test code works for a direct route and for a remote client.

## Non-goals

- No change to the `enable_local_ssh_access` fixture.
- No SSH test for the QEMU target. This is a later decision.

## Constraints

- The gateway IP is known only after boot. The serial shell reads it with `get_gateway_ip_address`.
- Today the client has a direct route to the gateway.
- Later the client runs on another machine. The exporter and coordinator run where the gateway is connected.

## Approaches

1. **Chosen: set the address at runtime, then use `SSHDriver`.** The test reads the IP over the serial shell. It sets the address on the `NetworkService` resource. `SSHDriver` connects with that address. For a remote client, labgrid routes the connection through the exporter. This keeps the test on labgrid's infrastructure.
2. **Plain `ssh` call from the test.** This is simple, but it bypasses labgrid. Rejected.
3. **Fixed IP in the config.** The IP is not known until boot. Rejected.

## Design

1. The test reads the gateway IP over the serial shell (`get_gateway_ip_address`).
2. The test sets the IP as the address of the `NetworkService` resource.
3. The test gets the `SSHDriver` from the target and runs `expr 2 + 3`.
4. The test checks the exit code and the output.
5. For a remote client, the exporter config adds `proxy_required` and `proxy` to the `NetworkService` extras. Labgrid then runs `ssh -W` through the exporter. The test code does not change.

## Verify before building

- The `NetworkService` object on the client accepts a new address after the target is created.
  `SSHDriver` reads the address at connect time, so this can work. A short spike makes sure that it works.

## Calls made

- The `shell` fixture stays. It reads the IP.
- When the SSH call replaces `shell.run`, remove the todo comment.

## Open questions for the user

- How does SSH log in? Key file or password? Which user? The config needs this.
