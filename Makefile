PYTHON ?= python3
export INDEX_ORIGIN ?= https://language-index.parkerhunt.me

.PHONY: site check serve deploy new try updates edition development publish status schedule

# Rebuild dist/ from the trial archives in data/.
site:
	$(PYTHON) -B tools/build.py

# Validate every archive, replay the scores, rebuild and check the site.
check:
	$(PYTHON) -B -m unittest evaluation.matched.development.test_study evaluation.matched.changes.test_overall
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

# List languages with a newer release, changing nothing.
updates:
	$(PYTHON) -B tools/cycle.py updates

# Install the newer releases, then build, time, score and check a new edition.
edition:
	$(PYTHON) -B tools/cycle.py run

# Check additional devices, preserving all published measurements.
development:
	$(PYTHON) -B tools/cycle.py refresh

# Put the edition that make edition prepared on GitHub and both sites.
publish:
	$(PYTHON) -B tools/cycle.py publish

# Show how far the current edition is.
status:
	$(PYTHON) -B tools/cycle.py status

# Run make edition every Sunday at 03:00.
schedule:
	$(PYTHON) -B tools/cycle.py schedule
