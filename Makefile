PYTHON ?= python3
export INDEX_ORIGIN ?= https://language-index.parkerhunt.me

.PHONY: site check serve deploy new try

# Rebuild dist/ from the trial archives in data/.
site:
	$(PYTHON) -B tools/build.py

# Validate every archive, replay the scores, rebuild and check the site.
check:
	$(PYTHON) -B -m evaluation.matched.publish
	$(PYTHON) -B tools/build.py
	$(PYTHON) -B tools/check.py

serve: site
	$(PYTHON) -m http.server 8000 --bind 127.0.0.1 --directory dist

deploy: check
	npx wrangler deploy

# Start a port for a new language: make new NAME="My Language"
new:
	$(PYTHON) -B tools/new.py $(NAME)

# Build one port and check all its answers: make try NAME=my_language TOOLS=/path/to/toolchain
TOOLS ?= /usr
try:
	$(PYTHON) -B tools/try.py $(NAME) --tools $(TOOLS) $(if $(ONLY),--only $(ONLY))
