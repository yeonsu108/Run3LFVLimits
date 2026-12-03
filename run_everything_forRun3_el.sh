dnnpath=~/github/anti_NanoAODRun3/DNN/DNN_1111_tauff_v1.1/electron/
datacardPrefix=datacards_1111_tauff_v1.1_el
outDir=${datacardPrefix}
logDir=${outDir}/logs
mkdir -p ${outDir} ${logDir}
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

python3 prepareShapesAndCards.py -p ${dnnpath}/v12_2022_postprocess_2/ -o ${outDir}/${datacardPrefix}_2022 -xsecfile files_el.yml -dataYear 2022 ${UNBLIND_FLAG} > ${logDir}/out_prepareShapesAndCards_2022.log 2>&1
python3 prepareShapesAndCards.py -p ${dnnpath}/v12_2022EE_postprocess_2/ -o ${outDir}/${datacardPrefix}_2022EE -xsecfile files_el.yml -dataYear 2022EE ${UNBLIND_FLAG} > ${logDir}/out_prepareShapesAndCards_2022EE.log 2>&1
python3 prepareShapesAndCards.py -p ${dnnpath}/v12_2023_postprocess_2/ -o ${outDir}/${datacardPrefix}_2023 -xsecfile files_el.yml -dataYear 2023 ${UNBLIND_FLAG} > ${logDir}/out_prepareShapesAndCards_2023.log 2>&1
python3 prepareShapesAndCards.py -p ${dnnpath}/v12_2023BPix_postprocess_2/ -o ${outDir}/${datacardPrefix}_2023BPix -xsecfile files_el.yml -dataYear 2023BPix ${UNBLIND_FLAG} > ${logDir}/out_prepareShapesAndCards_2023BPix.log 2>&1
python3 prepareShapesAndCards.py -p ${dnnpath}/v15_2024_postprocess_2/ -o ${outDir}/${datacardPrefix}_2024 -xsecfile files24_el.yml -dataYear 2024 ${UNBLIND_FLAG} > ${logDir}/out_prepareShapesAndCards_2024.log 2>&1

python3 run_all_limits.py ${outDir}/${datacardPrefix}_2022 > ${logDir}/out_run_all_limits_2022.log 2>&1
python3 plotLimitsPerCategory.py -limitfolder ${outDir}/${datacardPrefix}_2022 ${UNBLIND_FLAG} > ${logDir}/out_plotLimitsPerCategory_2022.log 2>&1
python3 printLimitLatexTable.py ${outDir}/${datacardPrefix}_2022 > ${outDir}/out_${datacardPrefix}_2022.tex 2> ${logDir}/out_printLimitLatexTable_2022.log

python3 run_all_limits.py ${outDir}/${datacardPrefix}_2022EE > ${logDir}/out_run_all_limits_2022EE.log 2>&1
python3 plotLimitsPerCategory.py -limitfolder ${outDir}/${datacardPrefix}_2022EE ${UNBLIND_FLAG} > ${logDir}/out_plotLimitsPerCategory_2022EE.log 2>&1
python3 printLimitLatexTable.py ${outDir}/${datacardPrefix}_2022EE > ${outDir}/out_${datacardPrefix}_2022EE.tex 2> ${logDir}/out_printLimitLatexTable_2022EE.log

python3 run_all_limits.py ${outDir}/${datacardPrefix}_2023 > ${logDir}/out_run_all_limits_2023.log 2>&1
python3 plotLimitsPerCategory.py -limitfolder ${outDir}/${datacardPrefix}_2023 ${UNBLIND_FLAG} > ${logDir}/out_plotLimitsPerCategory_2023.log 2>&1
python3 printLimitLatexTable.py ${outDir}/${datacardPrefix}_2023 > ${outDir}/out_${datacardPrefix}_2023.tex 2> ${logDir}/out_printLimitLatexTable_2023.log

python3 run_all_limits.py ${outDir}/${datacardPrefix}_2023BPix > ${logDir}/out_run_all_limits_2023BPix.log 2>&1
python3 plotLimitsPerCategory.py -limitfolder ${outDir}/${datacardPrefix}_2023BPix ${UNBLIND_FLAG} > ${logDir}/out_plotLimitsPerCategory_2023BPix.log 2>&1
python3 printLimitLatexTable.py ${outDir}/${datacardPrefix}_2023BPix > ${outDir}/out_${datacardPrefix}_2023BPix.tex 2> ${logDir}/out_printLimitLatexTable_2023BPix.log

python3 run_all_limits.py ${outDir}/${datacardPrefix}_2024 > ${logDir}/out_run_all_limits_2024.log 2>&1
python3 plotLimitsPerCategory.py -limitfolder ${outDir}/${datacardPrefix}_2024 ${UNBLIND_FLAG} > ${logDir}/out_plotLimitsPerCategory_2024.log 2>&1
python3 printLimitLatexTable.py ${outDir}/${datacardPrefix}_2024 > ${outDir}/out_${datacardPrefix}_2024.tex 2> ${logDir}/out_printLimitLatexTable_2024.log

datacardFolder=${outDir}/${datacardPrefix}_fullRun3
python3 prepareRun3Combine.py -o $datacardFolder \
    -p22     ${outDir}/${datacardPrefix}_2022 \
    -p22EE   ${outDir}/${datacardPrefix}_2022EE \
    -p23     ${outDir}/${datacardPrefix}_2023 \
    -p23BPix ${outDir}/${datacardPrefix}_2023BPix \
    -p24     ${outDir}/${datacardPrefix}_2024 \
    ${UNBLIND_FLAG} > ${logDir}/out_prepareRun3Combine_fullRun3.log 2>&1
python3 run_all_limits.py $datacardFolder > ${logDir}/out_run_all_limits_fullRun3.log 2>&1
python3 plotLimitsPerCategory.py -limitfolder $datacardFolder ${UNBLIND_FLAG} > ${logDir}/out_plotLimitsPerCategory_fullRun3.log 2>&1
python3 printLimitLatexTable.py $datacardFolder > ${outDir}/out_${datacardPrefix}_fullRun3.tex 2> ${logDir}/out_printLimitLatexTable_fullRun3.log
python3 run_all_impacts.py $datacardFolder > ${logDir}/out_run_all_impacts_fullRun3.log 2>&1

python3 run_all_impacts.py ${outDir}/${datacardPrefix}_2022 > ${logDir}/out_run_all_impacts_2022.log 2>&1
python3 run_all_impacts.py ${outDir}/${datacardPrefix}_2022EE > ${logDir}/out_run_all_impacts_2022EE.log 2>&1
python3 run_all_impacts.py ${outDir}/${datacardPrefix}_2023 > ${logDir}/out_run_all_impacts_2023.log 2>&1
python3 run_all_impacts.py ${outDir}/${datacardPrefix}_2023BPix > ${logDir}/out_run_all_impacts_2023BPix.log 2>&1
python3 run_all_impacts.py ${outDir}/${datacardPrefix}_2024 > ${logDir}/out_run_all_impacts_2024.log 2>&1
python3 run_all_gatherFailedFits.py $datacardFolder ${UNBLIND_FLAG} > ${logDir}/out_run_all_gatherFailedFits_fullRun3.log 2>&1
python3 plotLimitsInterpolation.py -limitfolder $datacardFolder ${UNBLIND_FLAG} > ${logDir}/out_plotLimitsInterpolation_fullRun3.log 2>&1

if [[ -n "${UNBLIND_FLAG}" ]]; then
    python3 run_all_postfits.py $datacardFolder > ${logDir}/out_run_all_postfits_fullRun3.log 2>&1
    python3 run_all_gof.py $datacardFolder > ${logDir}/out_run_all_gof_fullRun3.log 2>&1
    python3 printPostfitLatexTable.py $datacardFolder > ${logDir}/out_printPostfitLatexTable_fullRun3.log 2>&1
fi
