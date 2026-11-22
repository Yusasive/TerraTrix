#!/bin/sh
# Waits for the ERA5 downloads, then runs the heat and agreement stages for every crop's MAIN bucket.
#   sh scripts/climate_stages.sh            (run from the repository root; safe to re-run)
#
# - heat starts as soon as all 30 years of Tmax are on disk,
# - agreement as soon as all 30 years of ERA5 precipitation are,
# - a stage whose output already exists is skipped, so a re-run only does what is missing.
# It does not publish: publishing goes to the database you choose (docs/DEPLOY_RENDER.md, step 5).
set -u
cd "$(dirname "$0")/.." || exit 1
CROPS="maize rice sorghum cassava yam cowpea"
BUCKET=MAIN
YEARS=1996-2025
IND=data/derived/indicators

count() { ls "$1" 2>/dev/null | grep -c "^$2_[0-9]*\.nc$"; }
say() { printf '%s %s\n' "$(date '+%F %T')" "$*"; }

run_heat() {
  for crop in $CROPS; do
    out="$IND/${crop}_${BUCKET}_30y_heat.nc"
    if [ -f "$out" ]; then say "heat $crop: already done"; continue; fi
    say "heat $crop"
    uv run tt-pipeline compute-heat --crop "$crop" --bucket "$BUCKET" --years "$YEARS" \
      --rainfall "$IND/${crop}_${BUCKET}_30y_rainfall.nc" || say "heat $crop FAILED"
  done
}

run_agreement() {
  for crop in $CROPS; do
    out="$IND/${crop}_${BUCKET}_30y_agreement.nc"
    if [ -f "$out" ]; then say "agreement $crop: already done"; continue; fi
    say "agreement $crop"
    uv run tt-pipeline compute-agreement --crop "$crop" --bucket "$BUCKET" --years "$YEARS" \
      --rainfall "$IND/${crop}_${BUCKET}_30y_rainfall.nc" || say "agreement $crop FAILED"
  done
}

heat_done=0
agreement_done=0
while [ "$heat_done" -eq 0 ] || [ "$agreement_done" -eq 0 ]; do
  tmax=$(count data/raw/era5land_tmax era5land_tmax)
  precip=$(count data/raw/era5_precip era5_precip)
  if [ "$heat_done" -eq 0 ] && [ "$tmax" -ge 30 ]; then run_heat; heat_done=1; fi
  if [ "$agreement_done" -eq 0 ] && [ "$precip" -ge 30 ]; then run_agreement; agreement_done=1; fi
  [ "$heat_done" -eq 1 ] && [ "$agreement_done" -eq 1 ] && break
  say "waiting: Tmax $tmax/30, precipitation $precip/30"
  sleep 600
done
say "done: heat and agreement for $CROPS ($BUCKET)"
say "next: publish with  --indicators $IND  (and --flood-stack, --dsn); see docs/DEPLOY_RENDER.md"
