#!/bin/bash
# Overnight: per-test-class energy for the 5 RTPTorrent subjects (Java 8), 3 rounds each.
# Run inside:  conda activate jdk8
set -u
S=~/greenrt/rtpsubjects; LOG=~/greenrt/rtp_energy.log
export GREENRT_MVN_ARGS="-s $HOME/greenrt/rtp/settings-http.xml"
export GREENRT_RUNNER_DIR=$HOME/greenrt/rtp_energy/runner_jdk8
echo "=== start $(date) $(java -version 2>&1 | head -1)" >> $LOG
for P in jOOQ__jOOQ neuland__jade4j l0rdn1kk0n__wicket-bootstrap jsprit__jsprit jcabi__jcabi-github; do
  export GREENRT_PROJECT=$S/$P GREENRT_OUT=$HOME/greenrt/rtp_energy/$P
  mkdir -p $GREENRT_OUT
  echo "--- $P $(date)" >> $LOG
  python3 ~/greenrt/measure/measure_energy.py --rounds 3 >> $LOG 2>&1
  echo "--- $P finished $(date): ok rows $(grep -c ',ok,' $GREENRT_OUT/energy_runs.csv 2>/dev/null)" >> $LOG
done
echo "=== done $(date)" >> $LOG
