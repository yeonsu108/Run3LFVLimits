# LFVLimits

We base the toolbox on FCNC analysis limit toolbox.

Toolbox to derive upper limits for 2016/2017/2018  LFV TOP analysis
# Installation
```
cmsrel CMSSW_10_2_13
cd CMSSW_10_2_13/src
cmsenv
git clone https://github.com/cms-analysis/HiggsAnalysis-CombinedLimit.git HiggsAnalysis/CombinedLimit
cd HiggsAnalysis/CombinedLimit
cd $CMSSW_BASE/src/HiggsAnalysis/CombinedLimit
git fetch origin
git checkout v8.2.0
scramv1 b clean; scramv1 b # always make a clean build

cd $CMSSW_BASE/src
git clone https://github.com/cms-analysis/CombineHarvester.git CombineHarvester
cd CombineHarvester
git checkout 128e41eb70e12754cf084eb1eea622fe3722532b
cd -
mkdir UserCode
cd UserCode
git clone https://github.com/easilar/LFVTOPLimits.git LFVTOPLimits
cd $CMSSW_BASE/src
scram b -j 4

cd UserCode/LFVTOPLimits
git clone git@github.com:minerva1993/plotIt.git
cd plotIt/external
source build-external.sh
cd ..
make -j6
```
# Stay up to date
You can check that the above recipe is up to date by following the links
https://cms-analysis.github.io/HiggsAnalysis-CombinedLimit/latest/
and
https://cms-analysis.github.io/CombineHarvester/

# Run the limits
One line instruction:
`source run_everything_allYear.sh tag`

The `run_everything_allYear.sh` creates `datacards_20[16pre, 16post, 17, 18]_tag`, run limits, print limits, and run impacts.

**The input histogram path must be defined in** `run_everything_oneYear.sh`. You can use this to run a single year.


In detail:
Write the datacards and rootfiles suitable for combine (be careful that cross sections and sum of event weights are taken from `xsec.yml` and that for signal cross section is different than the one used in `plotIt`!)

`python prepareShapesAndCards.py -p /path/to/your/rootfiles`

Run combine to extract the limits

`python run_all_limits.py`

Plot the limits and print the values extrapolated to branching ratios

`python plotLimitsPerCategory.py`

All these python scripts are easily configurable, check what you can do with the `--help` option

To see how to do postfit plots, nuisance pulls, impacts, etc, have a look at the file: `run_everything_oneYear.sh`

You can also print limits in form of latex table with `printLimitLatexTable.py`

# To pay attention to

The signal cross section you use in 'xsec.yml' has to be propagated to `plotLimitsPerCategory.py` and to `printLimitLatexTable.py`. Note that `plotLimitsPerCategory.py` also needs the real, physical, expected signal cross section (for coupling one) to derive the limit on branching ratio.

# Script documentation

Script by script explanation (some might be slightly outdated or need minor modifications to adapt to different data taking year)

`convertPostfitShapesForPlotIt.py` makes the output of `combine` suitable for plotIt when deriving post-fit plots

`plotLimitsPerCategory.py` stores limit values inside a json file and makes the plot with limits on signal cross section per jet category and with all jet categories combined

`plot_syst.py` plots systematic shape variations (Up/Down vs Nominal) and ratio curves from Combine shape ROOT files (`TOP_LFV_*_shapes.root`) for signal couplings and background processes. Usage: `python3 plot_syst.py <input_dir> -c <coupling|all> [-p <procs>]`

`prepareShapesAndCards.py` based on the TH1 obtained from DNN evaluation / postprocessing, writes datacards and rootfiles to feed combine (taking care of systematics, auto-discovering external shape files such as `jes*`, `jer`, `metUnclust`, `tes`, `muonscale/smear`, `elescale/smear`, `hdamp`, `tune`, applying BTV POG Wiki naming `btagSFbc_*`/`btagSFlight_*` and Run 3 correlation scheme, rescaling to lumi\*Xsec/Nevent, etc). This code also writes several bash scripts to derive the limits with combine, perform the pre-approval checks (pulls and impact of systematics), post-fit shapes, ...

`printLimitLatexTable.py` print a latex pre-formatted table with limits taken from the json file produced by `plotLimitsPerCategory.py`

`run_all_impacts.py`, `run_all_limits.py`, `run_all_postfits.py` scripts used to automatize the full chain. It launches the various combine commands in the bash scripts written by `prepareShapesAndCards.py`

`run_withoutPrepCard.sh` same then `run_everything_for2016/7/8.sh` but without the datacard writing part

`setTDRStyle.C` used to be compliant with CMS style guidelines (used in `plotLimitsPerCategory.py`)

All the `xsec.yml` contain the cross section and number of generated events used by `prepareShapesAndCards.py` to apply proper normalization before limit setting

`update_an.sh` script used to automatize the update of the AN after generating new limits (writes the latex table with limits in the AN, change the limits and psotfit plots, etc). It has to be updated to whatever format will be decided for AN combining 2017 and 2018.


# Run 2 combination
One line:
`source run_everything_forRun2.sh tag`

In detail:
`run_everything_forRun2.sh` read datacards defined as `-p16pre/-p16post/17/17` and generate output folder with merged datacards. Then run limit, pull, impact in the directory

---

## Run 3 Notes (updated 2026-11-25)

For Run 3 (`2022`, `2022EE`, `2023`, `2023BPix`, `2024`), use `run_everything_forRun3_mu.sh`, `run_everything_forRun3_el.sh`, and `prepareRun3Combine.py`. Note that `Run3LFVLimits/` is listed in `NanoAODRun3/.gitignore`, so changes in this directory are not tracked by the `NanoAODRun3` repository.

- **Verified `prepareShapesAndCards.py` flags (single-dash)**:
  ```bash
  python3 prepareShapesAndCards.py \
      -p <postprocessed_dir> \
      -C <muon|electron> \
      -o <datacard_dir> \
      -xsecfile <files.yml> \
      -dataYear <2022|2022EE|2023|2023BPix|2024> \
      -applyxsec
  ```
- **CMS Object Review & TOP-23-008 updates reflected in `prepareShapesAndCards.py`** (see [`recommendations/Object_Review_TODO.md`](../../recommendations/Object_Review_TODO.md)):
  - **Luminosity (`XPOG-01`)**: `2023BPix` receives `lumi_1` and `lumi_2`; unrecognized `-dataYear` prints `[ERROR]` and exits.
  - **Lepton & Tau de-duplication (`EGM-04`, `MUO-03`, `MUO-05`, `TAU-01`, `TAU-07`)**: Unsplit `muid`/`muiso`/`mutrg`/`elecid`/`elecreco` are discarded whenever `*_stat`/`*_syst` variants exist; legacy `muonhighscale`/`muhighpt` are discarded when `muonscale`/`muonsmear` exist; inclusive `tauidjet`, 0%-variation `Highpt*`, and legacy aliases (`Uncert0/1`, `Systdm*`) are discarded so only decomposed `tauidjet*` sources remain (for `2024`, only `Stat1dm{0,1,10,11}2024`); `tauFFstat` and `tauFFsyst` are in `correlatedSys`.
  - **Lepton phase-space extrapolation (CMS TOP-23-008, added 2026-11-25)**: Correlated `lnN` nuisances `muExtra` (`1.005` for `channel == 'muon'`) and `elExtra` (`1.01` for `channel == 'electron'`) are added in `prepareShapesAndCards.py` when `not options.nosys`.
  - **JME & BTV**: Run 3 JES uses sub-era names (`2022`, `2022EE`, `2023`, `2023BPix`, `2024`), `jesEC2*`, `jesHF*`, and the 4 `jesFlavorPure*` sources (no `jesFlavorQCD`, no `jesHEM`). Fixed-WP Method 1a b-tagging uses `btagSFbc_correlated`, `btagSFbc_<era>`, `btagSFlight_correlated`, `btagSFlight_<era>`.
  - **Cross sections**: `xsec_tt` (`1.05`), `xsec_singleTop` (`1.25`), `xsec_Other` (`1.30`).

