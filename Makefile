.PHONY: test lint check

test:
	bash ubuntu/tests/test_network_utility.sh
	bash ubuntu/tests/test_pxe_setup.sh
	bash ubuntu/tests/test_tailscale_stack.sh

lint:
	shellcheck -S warning ubuntu/bin/network-utility ubuntu/lib/*.sh ubuntu/lib/install/*.sh ubuntu/install.sh macos/*.sh macos/bin/network-utility

check: lint test
