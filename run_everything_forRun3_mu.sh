dnnpath=~/github/anti_NanoAODRun3/DNN/DNN_1111_tauff_v1.1/muon/
datacardPrefix=datacards_1111_tauff_v1.1_mu
outDir=${datacardPrefix}
mkdir -p ${outDir}
UNBLIND_FLAG=""
for arg in "$@"; do
    case "$arg" in
        --unblind)
            UNBLIND_FLAG="--unblind"
            ;;
        *)
            echo "[ERROR] Unknown argument: $arg" >&2
            exit 1
            ;;
    esac
done

python3 prepareShapesAndCards.py -p ${dnnpath}/v12_2022_postprocess_2/ -o ${outDir}/${datacardPrefix}_2022 -xsecfile files_mu.yml -dataYear 2022 ${UNBLIND_FLAG}
python3 prepareShapesAndCards.py -p ${dnnpath}/v12_2022EE_postprocess_2/ -o ${outDir}/${datacardPrefix}_2022EE -xsecfile files_mu.yml -dataYear 2022EE ${UNBLIND_FLAG}
python3 prepareShapesAndCards.py -p ${dnnpath}/v12_2023_postprocess_2/ -o ${outDir}/${datacardPrefix}_2023 -xsecfile files_mu.yml -dataYear 2023 ${UNBLIND_FLAG}
python3 prepareShapesAndCards.py -p ${dnnpath}/v12_2023BPix_postprocess_2/ -o ${outDir}/${datacardPrefix}_2023BPix -xsecfile files_mu.yml -dataYear 2023BPix ${UNBLIND_FLAG}
python3 prepareShapesAndCards.py -p ${dnnpath}/v15_2024_postprocess_2/ -o ${outDir}/${datacardPrefix}_2024 -xsecfile files24_mu.yml -dataYear 2024 ${UNBLIND_FLAG}

python3 run_all_limits.py ${outDir}/${datacardPrefix}_2022
python3 plotLimitsPerCategory.py -limitfolder ${outDir}/${datacardPrefix}_2022 ${UNBLIND_FLAG}
python3 printLimitLatexTable.py ${outDir}/${datacardPrefix}_2022 > ${outDir}/out_${datacardPrefix}_2022.tex

python3 run_all_limits.py ${outDir}/${datacardPrefix}_2022EE
python3 plotLimitsPerCategory.py -limitfolder ${outDir}/${datacardPrefix}_2022EE ${UNBLIND_FLAG}
python3 printLimitLatexTable.py ${outDir}/${datacardPrefix}_2022EE > ${outDir}/out_${datacardPrefix}_2022EE.tex

python3 run_all_limits.py ${outDir}/${datacardPrefix}_2023
python3 plotLimitsPerCategory.py -limitfolder ${outDir}/${datacardPrefix}_2023 ${UNBLIND_FLAG}
python3 printLimitLatexTable.py ${outDir}/${datacardPrefix}_2023 > ${outDir}/out_${datacardPrefix}_2023.tex

python3 run_all_limits.py ${outDir}/${datacardPrefix}_2023BPix
python3 plotLimitsPerCategory.py -limitfolder ${outDir}/${datacardPrefix}_2023BPix ${UNBLIND_FLAG}
python3 printLimitLatexTable.py ${outDir}/${datacardPrefix}_2023BPix > ${outDir}/out_${datacardPrefix}_2023BPix.tex

python3 run_all_limits.py ${outDir}/${datacardPrefix}_2024
python3 plotLimitsPerCategory.py -limitfolder ${outDir}/${datacardPrefix}_2024 ${UNBLIND_FLAG}
python3 printLimitLatexTable.py ${outDir}/${datacardPrefix}_2024 > ${outDir}/out_${datacardPrefix}_2024.tex


datacardFolder=${outDir}/${datacardPrefix}_fullRun3
python3 prepareRun3Combine.py -o $datacardFolder \
    -p22     ${outDir}/${datacardPrefix}_2022 \
    -p22EE   ${outDir}/${datacardPrefix}_2022EE \
    -p23     ${outDir}/${datacardPrefix}_2023 \
    -p23BPix ${outDir}/${datacardPrefix}_2023BPix \
    -p24     ${outDir}/${datacardPrefix}_2024 \
    ${UNBLIND_FLAG}
python3 run_all_limits.py $datacardFolder
python3 plotLimitsPerCategory.py -limitfolder $datacardFolder ${UNBLIND_FLAG}
python3 printLimitLatexTable.py $datacardFolder > ${outDir}/out_${datacardPrefix}_fullRun3.tex
python3 run_all_impacts.py $datacardFolder

python3 run_all_impacts.py ${outDir}/${datacardPrefix}_2022
python3 run_all_impacts.py ${outDir}/${datacardPrefix}_2022EE
python3 run_all_impacts.py ${outDir}/${datacardPrefix}_2023
python3 run_all_impacts.py ${outDir}/${datacardPrefix}_2023BPix
python3 run_all_impacts.py ${outDir}/${datacardPrefix}_2024
python3 run_all_gatherFailedFits.py $datacardFolder ${UNBLIND_FLAG}
python3 plotLimitsInterpolation.py -limitfolder $datacardFolder ${UNBLIND_FLAG}

if [[ -n "${UNBLIND_FLAG}" ]]; then
    python3 run_all_postfits.py $datacardFolder
    python3 run_all_gof.py $datacardFolder
    python3 printPostfitLatexTable.py $datacardFolder
fi
