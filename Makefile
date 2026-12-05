SHELL_SCRIPTS := agent-sudo install.sh

.PHONY: test lint check install uninstall

test:
	python3 -B -W error::ResourceWarning -m unittest discover -s tests -v

lint:
	bash -n $(SHELL_SCRIPTS)
	@if command -v shellcheck >/dev/null; then shellcheck $(SHELL_SCRIPTS); else echo "shellcheck not installed, skipped"; fi
	python3 -I -c 'import sys; compile(open(sys.argv[1]).read(), sys.argv[1], "exec")' agent-sudo-helper
	sed 's/@USER@/nobody/' agent-sudo.sudoers > .agent-sudo.new && { visudo -cf .agent-sudo.new || { sed -i 's/, log_exit_status$$//' .agent-sudo.new && visudo -cf .agent-sudo.new; }; }; rc=$$?; rm -f .agent-sudo.new; exit $$rc
	@if command -v xmllint >/dev/null; then xmllint --noout io.github.tw527e.agent-sudo.policy; else echo "xmllint not installed, skipped"; fi

check: lint test

install:
	sudo ./install.sh install

uninstall:
	sudo ./install.sh remove
