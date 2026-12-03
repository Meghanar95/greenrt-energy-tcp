#!/bin/bash
# Overnight chain: 1) finish RTPTorrent download, verify, unpack, list  2) GREEDYE-style Maven measurement
set -u
R=~/greenrt/rtptorrent; LOG=~/greenrt/overnight.log
echo "start $(date)" >> $LOG
cd $R
while pgrep -f "wget -c -O rtp-torrent-v11.zip" >/dev/null; do sleep 60; done
# if wget stopped early, resume until complete (max 5 tries)
for i in 1 2 3 4 5; do
  if [ "$(md5sum rtp-torrent-v11.zip | cut -d' ' -f1)" = "1f7fa822b0cf155bd007a94d1a24a336" ]; then break; fi
  echo "md5 mismatch or incomplete, resuming (try $i) $(date)" >> $LOG
  wget -c -O rtp-torrent-v11.zip "https://zenodo.org/records/4046180/files/rtp-torrent-v11.zip?download=1" >> wget.log 2>&1
done
echo "md5: $(md5sum rtp-torrent-v11.zip) $(date)" >> $LOG
unzip -q -o rtp-torrent-v11.zip && echo "unzipped $(date)" >> $LOG
{ echo "== top"; ls -la; echo "== sizes"; du -sh */ 2>/dev/null | sort -h | tail -40;
  echo "== tree (3 levels)"; find . -maxdepth 3 -not -path "*/.git/*" | head -300; } > ~/greenrt/rtptorrent_listing.txt 2>&1
echo "listing written $(date)" >> $LOG
sleep 120   # let disk settle before energy measurement
cd ~/greenrt/measure && python3 ~/greenrt/night/measure_greedye_style.py >> ~/greenrt/greedye_style.log 2>&1
echo "greedye-style measurement finished $(date)" >> $LOG
