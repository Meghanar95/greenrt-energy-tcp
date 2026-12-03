#!/bin/bash
# Prepare the working directory used by the analysis scripts.
#   1) Apache Maven 3.9.9 sources (test sources feed GreedyE's TF-IDF; module layout locates PIT matrices)
#   2) PIT mutation matrices placed where data.load_pit() expects them
#   3) RTPTorrent v1.1 tables for the five subjects (download separately: doi 10.5281/zenodo.4046180)
# Usage: bash setup_work.sh /path/to/rtp-torrent   (the unzipped RTPTorrent folder; optional)
set -euo pipefail
W=${GREENRT_WORK:-work}; mkdir -p $W
cp data/maven/energy_runs.csv data/maven/main_sources.txt $W/
[ -d $W/maven ] || git clone --branch maven-3.9.9 --depth 1 https://github.com/apache/maven.git $W/maven
for f in data/maven/pit/*.mutations.xml; do
  m=$(basename $f .mutations.xml); mkdir -p $W/maven/$m/target/pit-reports; cp $f $W/maven/$m/target/pit-reports/mutations.xml
done
if [ $# -ge 1 ]; then
  R=$1
  for p in jOOQ@jOOQ neuland@jade4j l0rdn1kk0n@wicket-bootstrap jsprit@jsprit jcabi@jcabi-github; do
    d=$W/D_$p; mkdir -p $d
    cp $R/$p/$p.csv $R/$p/$p-patches.csv $R/$p/$p-offenders.csv $d/
    cp data/rtptorrent/${p//@/__}/energy_runs.csv data/rtptorrent/${p//@/__}/built_commits.csv $d/
    # optional: test sources at the measured commit (see measurement/pack_rtp.py) -> $d/test_sources.tsv
  done
fi
echo "work directory ready: $W"
