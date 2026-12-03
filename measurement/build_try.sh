#!/bin/bash
# Try to build and test each candidate RTPTorrent project at its last built commit, with JDK 8.
# Usage: bash build_try.sh  (run inside: conda activate jdk8)
set -u
R=~/greenrt/rtptorrent/rtp-torrent; S=~/greenrt/rtpsubjects; LOG=~/greenrt/rtp_build.log
SET=~/greenrt/rtp/settings-http.xml
mkdir -p $S
declare -A SHA=( [jOOQ@jOOQ]=e89f310cfaec [jcabi@jcabi-github]=5c6db56f3a6a [neuland@jade4j]=c122e07735b5
                 [l0rdn1kk0n@wicket-bootstrap]=490c08f8c318 [brettwooldridge@HikariCP]=db41b5e9eb58
                 [jsprit@jsprit]=80f9f9fa8e67 [Graylog2@graylog2-server]=787e299e0a8a )
echo "=== $(date) java: $(java -version 2>&1 | head -1)" >> $LOG
for P in "${!SHA[@]}"; do
  echo "--- $P ${SHA[$P]} $(date)" >> $LOG
  [ -d $S/$P ] || git clone -q $R/repo/$P $S/$P >> $LOG 2>&1
  cd $S/$P && git checkout -q -f ${SHA[$P]} >> $LOG 2>&1 || { echo "CHECKOUT FAILED $P" >> $LOG; continue; }
  if timeout 2400 mvn -B -s $SET -DskipTests install > $S/$P.build.txt 2>&1; then
    echo "BUILD OK $P" >> $LOG
    timeout 3600 mvn -B -s $SET -fae test > $S/$P.test.txt 2>&1
    echo "TEST rc=$? $P: $(grep -E 'Tests run:.*Fail' $S/$P.test.txt | tail -1)" >> $LOG
    echo "  surefire reports: $(find $S/$P -path '*surefire-reports*' -name 'TEST-*.xml' | wc -l)" >> $LOG
  else
    echo "BUILD FAILED $P: $(grep -E '\[ERROR\]' $S/$P.build.txt | head -3 | tr '\n' ' ' | cut -c1-400)" >> $LOG
  fi
done
echo "=== done $(date)" >> $LOG
