# Dansk Lydskrift build targets.
#   make font     build site/fonts from Noto Sans (needs uv)
#   make lexicon  build site/data/lexicon.tsv from the NST lexicon (needs node)
#   make banner   render site/og-image.png (needs uv and rsvg-convert)
#   make test     font shaping tests + converter tests
#   make site     assemble the deployable site into _site/
#   make serve    assemble and serve on http://localhost:8000

UV := uv run -q --with fonttools,brotli,uharfbuzz,skia-pathops python

.PHONY: all font lexicon banner test site serve
all: font lexicon banner test site

font:
	$(UV) font/build.py

lexicon:
	node lexicon/build.mjs

banner:
	$(UV) font/banner.py

test:
	$(UV) font/test_shaping.py
	node --test converter/test/*.test.js

site:
	rm -rf _site
	cp -r site _site
	mkdir -p _site/js
	cp converter/lydskrift.js converter/rules.js converter/sampa.js _site/js/

serve: site
	python3 -m http.server -d _site 8000
