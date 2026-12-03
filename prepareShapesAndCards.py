#! /bin/env python

# Python imports
import os, sys, stat, argparse, getpass, json
from datetime import datetime
from math import sqrt
import yaml
from collections import OrderedDict
from subprocess import call
import array

from symmetrize import smoothing, symmetrize

# to prevent pyroot to hijack argparse we need to go around
tmpargv = sys.argv[:]
sys.argv = []

# ROOT imports
import ROOT
ROOT.gROOT.SetBatch()
ROOT.PyConfig.IgnoreCommandLineOptions = True
sys.argv = tmpargv

hadNegBinForProcess = {}
hadNegBinErrForProcess = {}
def setNegativeBinsToZero(h, process):
    if not process in hadNegBinForProcess:
        hadNegBinForProcess[process] = False
    for i in range(1, h.GetNbinsX() + 1):
        if h.GetBinContent(i) < 0.:
            if not hadNegBinForProcess[process]:
                print('Remove negative bin in TH1 %s for process %s'%(h.GetTitle(), process))
            hadNegBinForProcess[process] = True
            h.SetBinContent(i, 0.)

def get_hist_regex(r):
    return '^%s(__.*(up|down))?$' % r

cmssw_base = os.environ['CMSSW_BASE']

parser = argparse.ArgumentParser(description='Create shape datacards ready for combine')
parser.add_argument('-p', '--path', action='store', dest='root_path', type=str, default=cmssw_base+'/src/UserCode/FCNCLimits/histos_suitable_for_limits_200101_2017/training_0101010101', help='Directory containing rootfiles with the TH1 used for limit settings')
parser.add_argument('-C', '--channel', action='store', dest='channel', type=str, default='', help='channel: muon / electron')
parser.add_argument('-l', '--luminosity', action='store', type=float, dest='luminosity', default=41529, help='Integrated luminosity (default is 41529 /pb)')
parser.add_argument('-o', '--output', action='store', dest='output', type=str, default='datacards_200101_2017', help='Output directory')
parser.add_argument('-applyxsec' , action='store', dest='applyxsec', type=bool, default=True, help='Reweight MC processes by Xsec/Nevt from yml config.')
parser.add_argument('-xsecfile' , action='store', dest='xsecfile', type=str, default='files24_mu.yml', help='YAML config file path with Xsec and Nevt.')
parser.add_argument('--nosys', action='store', dest='nosys', default=False, help='Consider or not systematic uncertainties (NB : bbb uncertainty is with another flag)')
parser.add_argument('--sysToAvoid', action='store', dest='sysToAvoid', nargs='+', default=[], help='Set it to exclude some of the systematics. Name should as in rootfile without the up/dowm postfix, e.g. --sysToAvoid pu hf')
parser.add_argument('--sysForSMtt', action='store', dest='sysForSMtt', nargs='+', default=['isr','fsr', 'pdfalphas','mescale','renscale','facscale','tune','hdamp','toppt'], help='Systematics affecting only SM tt.')
parser.add_argument('--sysForSig', action='store', dest='sysForSig', nargs='+', default=['isr','fsr','mescale','renscale','facscale'], help='Systematics affecting Signals (must be common with SMtt)')
parser.add_argument('--correlatedSys', action='store', dest='correlatedSys', nargs='+', default=['pu', 'isr', 'fsr', 'pdfalphas', 'mescale', 'renscale', 'facscale', 'tune', 'hdamp', 'toppt'], help='Systematics that are correlated accross years. NB: cross section unc are added by hand at the end of this script, go there to change correlation for them.')
parser.add_argument('-dataYear' , action='store', dest='dataYear', type=str, default='2024', help='Which year were the data taken? This has to be added in datacard entries in view of combination (avoid considering e.g. correlated lumi uncertainty accross years)')
parser.add_argument('--unblind', action='store_true', dest='unblind', default=False, help='Unblind observed data results (limits, NLL scan, impacts, postfit). Disabled by default.')

options = parser.parse_args()

channel = options.channel
if not channel:
    if 'muon' in options.root_path:
        channel = "muon"
    else:
        channel = "electron"


# Note: scale_breakdown (12 pt-binned mu/tau scale variations) was Run 2 legacy and is superseded by inclusive mescale/renscale/facscale.

correlatedSys = list(options.correlatedSys)

# JME (JES components correlated across all Run 3 eras per JME POG)
# Note: jesHEM was 2018 Run 2 only (HCAL issue repaired in LS2) and is excluded in Run 3.
# Note: jesFlavorQCD was Run 2 legacy and is superseded by 4 jesFlavorPure* sources in Run 3.
correlated_jes = ['jesAbsolute', 'jesBBEC1', 'jesEC2', 'jesHF', 'jesRelativeBal',
                  'jesFlavorPureGluon', 'jesFlavorPureQuark', 'jesFlavorPureCharm', 'jesFlavorPureBottom']
for j in correlated_jes:
    correlatedSys.extend([j, j + '_v12_', j + '_v15_'])

# BTV POG: Fixed-WP btagSFbc_correlated and btagSFlight_correlated (and legacy btagcorr) are correlated across Run 3 (btagSFbc_<era> and btagSFlight_<era> are uncorrelated per era)
correlated_btag = ['btagcorr', 'btagSFbc_correlated', 'btagSFlight_correlated']
correlatedSys.extend(correlated_btag)

# TAU POG & Fake Factor: DeepTau v2.5 era-independent systematics and pooled Run 3 fake factor uncertainties are correlated across all eras
correlated_tau = ['tauidjetSystalleras', 'tauidjetHighptsyst', 'tauidjetHighptextrap', 'tauFFsyst', 'tauFFstat']
correlatedSys.extend(correlated_tau)
correlatedSys.extend(['pdf'+str(i) for i in range(1, 101)])
# MUO POG: Muon momentum scale and ID/Iso/Trg systematic uncertainties correlated across Run 3
correlatedSys.extend(['muhighpt', 'muonhighscale', 'muonscale', 'muid_syst', 'muiso_syst', 'mutrg_syst'])
# EGM POG: Electron energy scale and ID/RECO systematic uncertainties correlated across Run 3
correlatedSys.extend(['elescale', 'elecid_syst', 'elecreco_syst'])

#options.sysToAvoid.extend(['muonhighscale', 'metUnclust'])
#options.sysToAvoid.extend(['tauidjetUncert1', 'tauidjetHighptstat_bin2', 'tauidjetHighptstat_bin1', 'tauidjetHighptstat', 'tauidjetHighptextrap','tauidjetHighptsyst','tauidjetSystalleras'])
#if options.dataYear == "2022EE":
#    options.sysToAvoid.extend(['tauidjetSystdm12022_postEE', 'tauidjetSystdm112022_postEE', 'tauidjetSystdm102022_postEE', 'tauidjetSystdm02022_postEE', 'tauidjetSyst2022_postEE'])
#elif options.dataYear == "2022":
#    options.sysToAvoid.extend(['tauidjetSystdm12022_preEE', 'tauidjetSystdm112022_preEE', 'tauidjetSystdm102022_preEE', 'tauidjetSystdm02022_preEE', 'tauidjetSyst2022_preEE'])
#elif options.dataYear == "2023BPix":
#    options.sysToAvoid.extend(['tauidjetSystdm12023_postBPix', 'tauidjetSystdm112023_postBPix', 'tauidjetSystdm102023_postBPix', 'tauidjetSystdm02023_postBPix', 'tauidjetSyst2023_postBPix'])
#elif options.dataYear == "2023":
#    options.sysToAvoid.extend(['tauidjetSystdm12023_preBPix', 'tauidjetSystdm112023_preBPix', 'tauidjetSystdm102023_preBPix', 'tauidjetSystdm02023_preBPix', 'tauidjetSyst2023_preBPix'])
#elif options.dataYear == "2024":
#    options.sysToAvoid.extend(['tauidjetSystdm12024', 'tauidjetSystdm112024', 'tauidjetSystdm102024', 'tauidjetSystdm02024', 'tauidjetSyst2024'])


sysForSMtt = options.sysForSMtt
sysForSMtt.extend(['pdf'+str(i) for i in range(1,101)])

sysForSig = options.sysForSig
sysForSig.extend(['pdf'+str(i) for i in range(1,101)])


# CMS_PdmVRun3Analysis.pdf (normtag_PHYSICS.json, Golden JSON, Era B excluded):
# 2022: 5.02+2.97=7.99, 2022EE: 5.81+17.78+3.09=26.68, 2023: 17.96, 2023BPix: 9.68, 2024: 109.82 fb^-1
years = {'2022': 7990.0, '2022EE': 26680.0, '2023': 17960.0, '2023BPix': 9680.0, '2024': 109820.0}
luminosity = years[options.dataYear]

individual_discriminants = { # support regex (allow to avoid ambiguities if many histogram contains same patterns)
        'DNN': get_hist_regex('h_dnn_pred_S5'),
        #Drawing input postfit - remove rebins, include scales, no need to draw all signals, run only cards for each year
        #'DNN': get_hist_regex('h_muon1_pt_S5'),
        #'DNN': get_hist_regex('h_tau1_pt_S5'),
        #'DNN': get_hist_regex('h_jet1_pt_S5'),
        #'DNN': get_hist_regex('h_jet2_pt_S5'),
        #'DNN': get_hist_regex('h_mutau_mass_S5'),
        }

discriminants = { # 'name of datacard' : list of tuple with (dicriminant ID, name in 'individual_discriminants' dictionary above). Make sure the 'name of datacard' ends with '_categoryName (for plot step)
    "DNN_st_lfv_cs" : [ (1, 'DNN')],
    "DNN_st_lfv_ct" : [ (1, 'DNN')],
    "DNN_st_lfv_cv" : [ (1, 'DNN')],
    "DNN_st_lfv_us" : [ (1, 'DNN')],
    "DNN_st_lfv_ut" : [ (1, 'DNN')],
    "DNN_st_lfv_uv" : [ (1, 'DNN')],
    #key does matter when removeing qcd-relavant discriminant below
    }

# IF you change Bkg Def, don't forget to change also the backgrounds list in main and the systematics for cross sections

if channel == 'muon':
    sig_map = {
        'st_lfv_cs': ['hist_TCMuTau-LFV-Scalar.root', 'hist_TTtoCMuTau-LFV-Scalar.root'],
        'st_lfv_ct': ['hist_TCMuTau-LFV-Tensor.root', 'hist_TTtoCMuTau-LFV-Tensor.root'],
        'st_lfv_cv': ['hist_TCMuTau-LFV-Vector.root', 'hist_TTtoCMuTau-LFV-Vector.root'],
        'st_lfv_us': ['hist_TUMuTau-LFV-Scalar.root', 'hist_TTtoUMuTau-LFV-Scalar.root'],
        'st_lfv_ut': ['hist_TUMuTau-LFV-Tensor.root', 'hist_TTtoUMuTau-LFV-Tensor.root'],
        'st_lfv_uv': ['hist_TUMuTau-LFV-Vector.root', 'hist_TTtoUMuTau-LFV-Vector.root'],
    }
    data_files = ['hist_Muon.root']
else:
    sig_map = {
        'st_lfv_cs': ['hist_TCETau-LFV-Scalar.root', 'hist_TTtoCETau-LFV-Scalar.root'],
        'st_lfv_ct': ['hist_TCETau-LFV-Tensor.root', 'hist_TTtoCETau-LFV-Tensor.root'],
        'st_lfv_cv': ['hist_TCETau-LFV-Vector.root', 'hist_TTtoCETau-LFV-Vector.root'],
        'st_lfv_us': ['hist_TUETau-LFV-Scalar.root', 'hist_TTtoUETau-LFV-Scalar.root'],
        'st_lfv_ut': ['hist_TUETau-LFV-Tensor.root', 'hist_TTtoUETau-LFV-Tensor.root'],
        'st_lfv_uv': ['hist_TUETau-LFV-Vector.root', 'hist_TTtoUETau-LFV-Vector.root'],
    }
    data_files = ['hist_Egamma.root']

processes_mapping = {
    'tt': ['hist_TTto2L2Nu.root', 'hist_TTtoLNu2Q.root'],
    'singleTop': [
        # s-channel
        'hist_TBbar_s-channel.root', 'hist_TbarB_s-channel.root',
        'hist_TBbarto2Q_s-channel.root', 'hist_TBbartoLNu_s-channel.root',
        'hist_TbarBto2Q_s-channel.root', 'hist_TbarBtoLNu_s-channel.root',
        # t-channel decay-split (2022-2023 naming)
        'hist_TQbarto2Q-t-channel.root', 'hist_TQbartoLNu-t-channel.root',
        'hist_TbarQto2Q-t-channel.root', 'hist_TbarQtoLNu-t-channel.root',
        # t-channel decay-split (2024 naming)
        'hist_TBbarQto2Q_t-channel.root', 'hist_TBbarQtoLNu_t-channel.root',
        'hist_TbarBQto2Q_t-channel.root', 'hist_TbarBQtoLNu_t-channel.root',
        # tW
        'hist_TWminusto2L2Nu.root', 'hist_TWminusto4Q.root', 'hist_TWminustoLNu2Q.root',
        'hist_TbarWplusto2L2Nu.root', 'hist_TbarWplusto4Q.root', 'hist_TbarWplustoLNu2Q.root'
    ],
    'other': [
        'hist_TTto4Q.root', 'hist_WW.root', 'hist_WZ.root', 'hist_ZZ.root',
        # DY (2022-2023 & 2024 naming)
        'hist_DYto2L-2Jets_MLL-10to50.root', 'hist_DYto2L-2Jets_MLL-50.root',
        'hist_DYto2E-2Jets_MLL-10-50.root', 'hist_DYto2E-2Jets_MLL-50.root',
        'hist_DYto2Mu-2Jets_MLL-10-50.root', 'hist_DYto2Mu-2Jets_MLL-50.root',
        'hist_DYto2Tau-2Jets_MLL-10-50.root', 'hist_DYto2Tau-2Jets_MLL-50.root',
        # W+Jets (2022-2023 & 2024 naming)
        'hist_WtoLNu-2Jets_0J.root', 'hist_WtoLNu-2Jets_1J.root', 'hist_WtoLNu-2Jets_2J.root',
        'hist_WtoENu-4Jets.root', 'hist_WtoMuNu-4Jets.root', 'hist_WtoTauNu-4Jets.root',
        'hist_TTHto2B.root', 'hist_TTHtoNon2B.root', 'hist_TTWtoQQ.root', 'hist_TTZtoQQ.root',
        'hist_QCD_.*'
    ],
    'data_obs': data_files
}
processes_mapping.update(sig_map)
print (processes_mapping)

smTTlist = ['tt'] # for systematics affecting only SM tt
lfvlist = ['st_lfv_cs','st_lfv_ct','st_lfv_cv','st_lfv_uv','st_lfv_ut','st_lfv_us']

if options.applyxsec:
    # Auto-resolve xsecfile if default is used
    script_dir = os.path.dirname(os.path.abspath(__file__))
    if options.xsecfile == 'files24_mu.yml':
        if options.dataYear == '2024':
            options.xsecfile = 'files24_mu.yml' if channel == 'muon' else 'files24_el.yml'
        else:
            options.xsecfile = 'files_mu.yml' if channel == 'muon' else 'files_el.yml'

    if not os.path.exists(options.xsecfile):
        cand = os.path.join(script_dir, options.xsecfile)
        if os.path.exists(cand):
            options.xsecfile = cand

    print("Loading cross section file: %s" % options.xsecfile)
    with open(options.xsecfile, 'r') as xsec_file:
        xsec_data = yaml.safe_load(xsec_file)
    if not xsec_data:
        print("Error loading the cross section file %s"%options.xsecfile)
        sys.exit(1)

def main():
    """Main function"""
    signals = ['st_lfv_cs','st_lfv_ct','st_lfv_cv','st_lfv_uv','st_lfv_ut','st_lfv_us']
    backgrounds = ['tt', 'other' , 'singleTop']
    #backgrounds = ['tt', 'other' , 'singleTop', 'misID', 'misID_tt']

    #print("Background considered: ", backgrounds)

    for signal in signals:
        for key, value in discriminants.items():
            print(key, value)
        dicriminants_per_signal = dict((key,value) for key, value in discriminants.items() if signal in key)
        for discriminant in dicriminants_per_signal.keys() :
            prepareShapes(backgrounds, [signal], dicriminants_per_signal[discriminant], discriminant)

def merge_histograms(process, fin, histogram, destination):
    """
    Merge two histograms together. If the destination histogram does not exist, it
    is created by cloning the input histogram

    Parameters:

    process         Name of the current process
    histogram       Pointer to TH1 to merge
    destination     Dict of destination histograms. The key is the current category.

    Return:
    The merged histogram
    """

    if not histogram:
        raise Exception('Missing histogram for %r. This should not happen.' % process)

    #if histogram.GetEntries() == 0:
    #    return

    # Rescale histogram to luminosity, if it's not data
    if not 'data' in process:
        histogram.Scale(luminosity)

    d = destination
    if not d:
        d = histogram.Clone()
        d.SetDirectory(ROOT.nullptr)
    else:
        d.Add(histogram)
    setNegativeBinsToZero(d, process)

    return d


def prepareFile(processes_map, categories_map, root_path, discriminant):
    """
    Prepare a ROOT file suitable for Combine Harvester.

    The structure is the following:
      1) Each observable is mapped to a subfolder. The name of the folder is the name of the observable
      2) Inside each folder, there's a bunch of histogram, one per background and signal hypothesis. The name of the histogram is the name of the background.
    """

    import re

    print("Preparing ROOT file for %s..."%discriminant)

    output_filename = os.path.join(options.output, 'shapes_%s.root' % (discriminant))
    if not os.path.exists(os.path.dirname(output_filename)):
        os.makedirs(os.path.dirname(output_filename))

    files = [os.path.join(root_path, f) for f in os.listdir(root_path) if f.endswith('.root')]

    # Gather a list of inputs files for each process.
    # The key is the process identifier, the value is a list of files
    # If more than one file exist for a given process, the histograms of each file will
    # be merged together later
    processes_files = {}
    for process, paths in processes_map.items():
        process_files = []
        for path in paths:
            r = re.compile(path, re.IGNORECASE)
            process_files += [f for f in files if r.search(f)]
        if len(process_files) == 0:
          print('Warning: no file found for %s'%process)
        processes_files[process] = process_files
        print("Files found for %s: "%(process), [os.path.basename(filename) for filename in process_files])

    # Create the list of histograms (nominal + systematics) for each category
    # we are interested in.
    # The key is the category name, and the value is a list of histogram. The list will always
    # contain at least one histogram (the nominal histogram), and possibly more, two per systematic (up & down variation)
    histogram_names = {}
    for discriminant_tuple in categories_map[discriminant]:
        discriminant_name = discriminant_tuple[1]
        r = re.compile(individual_discriminants[discriminant_name], re.IGNORECASE)
        #f = ROOT.TFile.Open(processes_files.values()[0][0])
        f = ROOT.TFile.Open(processes_files['tt'][0])
        histogram_names[discriminant_name] = [n.GetName() for n in f.GetListOfKeys() if r.search(n.GetName())]
        f.Close()


    # Extract list of systematics from the list of histograms derived above
    # This code assumes that *all* categories contains the same systematics (as it should)
    # The systematics list is extracted from the histogram list of the first category
    # The list of expanded histogram name is also extract (ie, regex -> full histogram name)
    systematics = set()
    histograms = {}
    systematics_regex = re.compile('__(.*)(up|down)$', re.IGNORECASE)
    #print("Histogram names :", histogram_names)
    for category, histogram_names in histogram_names.items():
        for histogram_name in histogram_names:
            #print("Histogram name :" , histogram_name)
            m = systematics_regex.search(histogram_name)
            if m:
                # It's a systematic histogram
                systematics.add(m.group(1))
            else:
                nominal_name = histogram_name
                if category in histograms:
                    # Check that the regex used by the user only match 1 histogram
                    if histograms[category] != nominal_name:
                        raise Exception("The regular expression used for category %r matches more than one histogram: %r and %r" % (category, nominal_name, histograms[category]))
                histograms[category] = nominal_name

    # Also check if external systematic files exist for tt processes (hdamp, tune), tau energy scale (tes), lepton scale/smearing, or JME (jes*, jer, metUnclust)
    # [JME-03 Option 2] Sub-era specific JES naming (2022, 2022EE, 2023, 2023BPix, 2024)
    jes_year = str(options.dataYear)
    ext_jme = [
        'jesAbsolute', 'jesAbsolute_' + jes_year,
        'jesBBEC1', 'jesBBEC1_' + jes_year,
        'jesRelativeBal', 'jesRelativeSample_' + jes_year,
        'jesFlavorPureGluon', 'jesFlavorPureQuark',
        'jesFlavorPureCharm', 'jesFlavorPureBottom',
        'jesEC2', 'jesEC2_' + jes_year,
        'jesHF', 'jesHF_' + jes_year,
        'jer', 'metUnclust',
    ]
    for ext_s in ['hdamp', 'tune', 'tes', 'muonscale', 'muonsmear', 'elescale', 'elesmear'] + ext_jme:
        target_procs = smTTlist if ext_s in ['hdamp', 'tune'] else [p for p in processes_files if 'data' not in p]
        found_ext = False
        for proc in target_procs:
            if found_ext:
                break
            if proc in processes_files:
                for pf in processes_files[proc]:
                    if os.path.exists(pf.replace('.root', '__' + ext_s + 'up.root')):
                        systematics.add(ext_s)
                        found_ext = True
                        break

    if any(s.startswith('btagSF') for s in systematics):
        systematics.discard('btagcorr')
        systematics.discard('btaguncorr')
    if 'muid_stat' in systematics or 'muid_syst' in systematics:
        systematics.discard('muid')
    if 'muiso_stat' in systematics or 'muiso_syst' in systematics:
        systematics.discard('muiso')
    if 'mutrg_stat' in systematics or 'mutrg_syst' in systematics:
        systematics.discard('mutrg')
    if 'muonscale' in systematics or 'muonsmear' in systematics:
        systematics.discard('muonhighscale')
        systematics.discard('muhighpt')
    if 'elecid_stat' in systematics or 'elecid_syst' in systematics:
        systematics.discard('elecid')
    if 'elecreco_stat' in systematics or 'elecreco_syst' in systematics:
        systematics.discard('elecreco')
    # [TAU-01] TAU POG DeepTau2018v2p5VSjet: keep only the orthogonal decomposed sub-sources.
    #  - inclusive 'tauidjet' (quadrature sum / POG total) double-counts the decomposed sub-sources
    #  - legacy aliases (tauidjetUncert0/1, tauidjetSystdm*) are exact copies of tauidjetStat1dm*
    #  - tauidjetHighpt* are 0% variations (analysis uses flag="dm"; high-pT keys equal nominal in all bundled JSONs)
    if any(s.startswith('tauidjet') and s != 'tauidjet' for s in systematics):
        systematics.discard('tauidjet')
    for s in list(systematics):
        if s.startswith('tauidjetUncert') or s.startswith('tauidjetSystdm') or s.startswith('tauidjetHighpt'):
            systematics.discard(s)
    # [TAU-02] 2024_Summer24 provides only DM-binned nom/up/down, routed into tauidjetStat1dm{0,1,10,11}2024 (option A-1).
    if options.dataYear == '2024':
        for s in list(systematics):
            if s.startswith('tauidjet') and not s.startswith('tauidjetStat1dm'):
                systematics.discard(s)
    print("Found the following systematics in rootfiles: ", systematics)
    if options.sysToAvoid:
        for sysToAvoid in options.sysToAvoid:
            if sysToAvoid in systematics:
                systematics.remove(sysToAvoid)

    cms_systematics = [CMSNamingConvention(s,options) for s in systematics]

    def dict_get(dict, name):
        if name in dict:
            return dict[name]
        else:
            return None

    # Create final shapes
    shapes = {}
    for category, original_histogram_name in histograms.items():
        shapes[category] = {}
        for process, process_files in processes_files.items():
            shapes[category][process] = {}

            print ("process: ", process, " process files: ", process_files)
            for process_file in process_files:
                f = ROOT.TFile.Open(process_file)
                TH1 = f.Get(original_histogram_name)
                process_file_basename = os.path.basename(process_file)
                #if 'fake_' in process_file_basename: #for misID separated fit
                #    process_file_basename = process_file_basename.replace('fake_', '')
                if not TH1:
                    sys.exit()
                if options.applyxsec and not 'data' in process:
                    xsec = xsec_data[process_file_basename]['cross-section']
                    #nevt = xsec_data[process_file_basename]['generated-events']
                    histFornevt = f.Get('hcounter')
                    nevt = histFornevt.GetBinContent(2)
                    TH1.Scale(xsec/float(nevt))
                shapes[category][process]['nominal'] = merge_histograms(process, f, TH1, dict_get(shapes[category][process], 'nominal'))
                if not "data" in process:
                    for systematic in systematics:
                        if systematic in [item for item in sysForSMtt if item not in sysForSig] \
                            and not process in smTTlist: continue
                        if systematic in sysForSMtt and not process in lfvlist + smTTlist: continue
                        for variation in ['up', 'down']:
                            key = CMSNamingConvention(systematic,options) + variation.capitalize()
                            TH1_syst = f.Get(original_histogram_name + '__' + systematic + variation)
                            if not TH1_syst:
                                # Check if separate external systematic file exists (e.g. hist_TTto2L2Nu__hdampup.root)
                                ext_filename = process_file.replace('.root', '__' + systematic + variation + '.root')
                                if os.path.exists(ext_filename):
                                    f_ext = ROOT.TFile.Open(ext_filename)
                                    if f_ext and not f_ext.IsZombie():
                                        h_ext = f_ext.Get(original_histogram_name)
                                        if h_ext:
                                            TH1_syst = h_ext.Clone(original_histogram_name + '__' + systematic + variation)
                                            TH1_syst.SetDirectory(ROOT.nullptr)
                                    if f_ext: f_ext.Close()
                            if not TH1_syst:
                                # Some of misID processes are empty, just continue
                                print("EMPTY HISTO!!!!: ", process_file, original_histogram_name + '__' + systematic + variation)
                                continue
                                #sys.exit()
                            if options.applyxsec and not 'data' in process and TH1_syst:
                                TH1_syst.Scale(xsec/float(nevt))
                            shapes[category][process][key] = merge_histograms(process, f, TH1_syst, dict_get(shapes[category][process], key))
                f.Close()

    arr = array.array('d',[0.01, 1, 2, 5, 10, 30, 100])
    #postfit muon pt
    #arr = array.array('d',[0, 20, 40, 60, 80, 100, 120, 140, 160, 180, 200, 220, 240, 260, 280, 300, 320, 340, 360, 380, 400])

    output_file = ROOT.TFile.Open(output_filename, 'recreate')
    for category, processes in shapes.items():
        output_file.mkdir(category).cd()
        for process, systematics_ in processes.items():
            for systematic, histogram in systematics_.items():
                histogram.SetName(process if systematic == 'nominal' else process + '__' + systematic)

                hname = histogram.GetName()

                #if ('tune' in hname) or ('hdamp' in hname) or ('jes' in hname and 'other' in hname) or ('jer' in hname and 'other' in hname):
                if ('tune' in hname) or ('hdamp' in hname) or ('jes' in hname and 'other' in hname) or ('jer' in hname and 'other' in hname):
                #if ('tune' in hname) or ('hdamp' in hname) or \
                #   ('jes' in hname and 'other' in hname) or \
                #   ('jer' in hname and 'other' in hname) or \
                #   ('jer' in hname and 'singleTop' in hname) or \
                #   ('fsr' in hname and 'other' in hname) or \
                #   ('muhighpt' in hname and 'other' in hname) or \
                #   ('metUnclust' in hname and 'other' in hname):

                    h_nom = shapes[category][process]['nominal']
                    h_nom.SetDirectory(ROOT.nullptr)

                    # Process up and down simultaneously
                    if 'Down' in systematic: continue
                    hist_up = histogram
                    hist_up = smoothing(hist_up, h_nom)

                    hist_dn = shapes[category][process][systematic.replace('Up', 'Down')]
                    hist_dn.SetName(process if systematic == 'nominal' else process + '__' + systematic.replace('Up', 'Down'))
                    hist_dn = smoothing(hist_dn, h_nom)

                    hist_up = hist_up.Rebin(len(arr)-1, hist_up.GetName(), arr)
                    hist_dn = hist_dn.Rebin(len(arr)-1, hist_dn.GetName(), arr)
                    h_nom = h_nom.Rebin(len(arr)-1, h_nom.GetName(), arr)

                    #postfit
                    #hist_up.SetBinContent(hist_up.GetNbinsX(), hist_up.GetBinContent(hist_up.GetNbinsX()) + hist_up.GetBinContent(hist_up.GetNbinsX()+1))
                    #hist_up.SetBinContent(hist_up.GetNbinsX()+1, 0)
                    #hist_dn.SetBinContent(hist_dn.GetNbinsX(), hist_dn.GetBinContent(hist_dn.GetNbinsX()) + hist_dn.GetBinContent(hist_dn.GetNbinsX()+1))
                    #hist_dn.SetBinContent(hist_dn.GetNbinsX()+1, 0)
                    #h_nom.SetBinContent(h_nom.GetNbinsX(), h_nom.GetBinContent(h_nom.GetNbinsX()) + h_nom.GetBinContent(h_nom.GetNbinsX()+1))
                    #h_nom.SetBinContent(h_nom.GetNbinsX()+1, 0)
                    #hist_up.SetBinError(hist_up.GetNbinsX(), sqrt(pow(hist_up.GetBinError(hist_up.GetNbinsX()),2) + pow(hist_up.GetBinError(hist_up.GetNbinsX()+1),2)))
                    #hist_up.SetBinError(hist_up.GetNbinsX()+1, 0)
                    #hist_dn.SetBinError(hist_dn.GetNbinsX(), sqrt(pow(hist_dn.GetBinError(hist_dn.GetNbinsX()),2) + pow(hist_dn.GetBinError(hist_dn.GetNbinsX()+1),2)))
                    #hist_dn.SetBinError(hist_dn.GetNbinsX()+1, 0)
                    #h_nom.SetBinError(h_nom.GetNbinsX(), sqrt(pow(h_nom.GetBinError(h_nom.GetNbinsX()),2) + pow(h_nom.GetBinError(h_nom.GetNbinsX()+1),2)))
                    #h_nom.SetBinError(h_nom.GetNbinsX()+1, 0)

                    hist_up_to_Write = symmetrize(hist_up, hist_dn, h_nom)
                    hist_dn_to_Write = symmetrize(hist_dn, hist_up, h_nom)

                    hist_up_to_Write.Write()
                    hist_dn_to_Write.Write()

                else:
                    histogram = histogram.Rebin(len(arr)-1, histogram.GetName(), arr)

                    #postfit
                    #histogram.SetBinContent(histogram.GetNbinsX(), histogram.GetBinContent(histogram.GetNbinsX()) + histogram.GetBinContent(histogram.GetNbinsX()+1))
                    #histogram.SetBinContent(histogram.GetNbinsX()+1, 0)
                    #histogram.SetBinError(histogram.GetNbinsX(), sqrt(pow(histogram.GetBinError(histogram.GetNbinsX()),2) + pow(histogram.GetBinError(histogram.GetNbinsX()+1),2)));
                    #histogram.SetBinError(histogram.GetNbinsX()+1, 0)

                    histogram.Write()

        output_file.cd()

    output_file.Close()
    #print("Done. File saved as %r" % output_filename)

    return output_filename, cms_systematics

def prepareShapes(backgrounds, signals, discriminant, discriminantName):
    # Backgrounds is a list of string of the considered backgrounds corresponding to entries in processes_mapping 
    # Signals is a list of string of the considered signals corresponding to entries in processes_mapping 
    # discriminant is the corresponding entry in the dictionary discriminants 

    import CombineHarvester.CombineTools.ch as ch
    root_path = options.root_path

    file, systematics = prepareFile(processes_mapping, discriminants, root_path, discriminantName)
    #call(['python', 'symmetrize.py', options.output, file, options.dataYear], shell=False)

    for signal in signals :
        cb = ch.CombineHarvester()
        cb.AddObservations(['*'], [''], ['_%s'%options.dataYear], [''], discriminant)
        cb.AddProcesses(['*'], [''], ['_%s'%options.dataYear], [''], [signal], discriminant, True)
        cb.AddProcesses(['*'], [''], ['_%s'%options.dataYear], [''], backgrounds, discriminant, False)

        # Systematics
        if not options.nosys:
            for systematic in systematics:
                # Guard against legacy Run 2 pt-binned scale variations if present
                if any(sub in systematic for sub in ['mu1ta1', 'mu1ta2', 'mu2ta1', 'mu2ta2']): continue
                systematic_only_for_SMtt = False
                systematic_only_for_Sig = False

                for systSMtt in sysForSMtt:
                    if CMSNamingConvention(systSMtt,options) == systematic:
                        systematic_only_for_SMtt = True
                for systSig in sysForSig:
                    if CMSNamingConvention(systSig,options) == systematic:
                        systematic_only_for_Sig = True
                if not systematic_only_for_SMtt and not systematic_only_for_Sig:
                    #print("No tt , no signal")
                    cb.cp().AddSyst(cb, systematic, 'shape', ch.SystMap()(1.00))
                elif systematic_only_for_SMtt and not systematic_only_for_Sig:
                    cb.cp().AddSyst(cb, systematic, 'shape', ch.SystMap('process')(smTTlist, 1.00))
                elif not systematic_only_for_SMtt and systematic_only_for_Sig:
                    cb.cp().AddSyst(cb, systematic, 'shape', ch.SystMap('process')([signal], 1.00))
                else:
                    cb.cp().AddSyst(cb, systematic, 'shape', ch.SystMap('process')(smTTlist+[signal], 1.00))

            #Lumi corr. https://twiki.cern.ch/twiki/bin/view/CMS/LumiRecommendationsRun3
            if '2022' in options.dataYear:
                cb.cp().AddSyst(cb, 'lumi_1', 'lnN', ch.SystMap()(1.0138))
            elif '2023' in options.dataYear:
                cb.cp().AddSyst(cb, 'lumi_1', 'lnN', ch.SystMap()(1.0017))
                cb.cp().AddSyst(cb, 'lumi_2', 'lnN', ch.SystMap()(1.0127))
            elif '2024' in options.dataYear:
                cb.cp().AddSyst(cb, 'lumi_1', 'lnN', ch.SystMap()(1.0020))
                cb.cp().AddSyst(cb, 'lumi_2', 'lnN', ch.SystMap()(1.0068))
                cb.cp().AddSyst(cb, 'lumi_3', 'lnN', ch.SystMap()(1.0144))
            else:
                msg = f"[ERROR] prepareShapes: Unrecognized options.dataYear='{options.dataYear}' for luminosity uncertainty assignment"
                print(msg)
                raise RuntimeError(msg)

            # Cross section normalization uncertainties (Run 3 values aligned with AN and references)
            cb.cp().AddSyst(cb, 'xsec_tt', 'lnN', ch.SystMap('process')(['tt'], 1.05)) # Run 3 NNLO+NNLL ~5%
            cb.cp().AddSyst(cb, 'xsec_singleTop', 'lnN', ch.SystMap('process')(['singleTop'], 1.25)) # Run 3 AN prior 25%
            cb.cp().AddSyst(cb, 'xsec_Other', 'lnN', ch.SystMap('process')(['other'], 1.30)) # W+jets, diboson, DY 30% prior
            # Note: Individual TTX (ttH, ttW, ttZ), vv, dy, wjets are merged into 'other' in Combine;
            # detailed sub-components are granularly separated in plotIt configs.

            # Phase-space extrapolation uncertainty on lepton isolation/ID SFs (CMS TOP-23-008: 0.5% muon, 1.0% electron)
            if channel == 'muon':
                cb.cp().AddSyst(cb, 'muExtra', 'lnN', ch.SystMap()(1.005))
            elif channel == 'electron':
                cb.cp().AddSyst(cb, 'elExtra', 'lnN', ch.SystMap()(1.01))
            else:
                msg = f"[ERROR] prepareShapes: Unrecognized channel='{channel}' for lepton phase-space extrapolation uncertainty"
                print(msg)
                raise RuntimeError(msg)

            #cb.cp().AddSyst(cb, 'rate_misID', 'rateParam', ch.SystMap('process')(['misID'], 1.0))
            #cb.cp().AddSyst(cb, 'rate_misID_tt', 'rateParam', ch.SystMap('process')(['misID_tt'], 1.0))
            #cb.cp().AddSyst(cb, 'rate_misID', 'lnN', ch.SystMap('process')(['misID'], 2.0))
            #cb.cp().AddSyst(cb, 'rate_misID_tt', 'lnN', ch.SystMap('process')(['misID_tt'], 1.5))

            #postfit, fully uncorrelate unc
            #if '2016' in options.dataYear:
            #    cb.cp().AddSyst(cb, 'CR_lumi_uncorr_2016', 'lnN', ch.SystMap()(1.01))
            #    cb.cp().AddSyst(cb, 'CR_lumi_corr_161718', 'lnN', ch.SystMap()(1.006))
            #elif options.dataYear == '2017':
            #    cb.cp().AddSyst(cb, 'CR_lumi_uncorr_2017', 'lnN', ch.SystMap()(1.02))
            #    cb.cp().AddSyst(cb, 'CR_lumi_corr_161718', 'lnN', ch.SystMap()(1.009))
            #    cb.cp().AddSyst(cb, 'CR_lumi_corr_1718', 'lnN', ch.SystMap()(1.006))
            #elif options.dataYear == '2018':
            #    cb.cp().AddSyst(cb, 'CR_lumi_uncorr_2018', 'lnN', ch.SystMap()(1.015))
            #    cb.cp().AddSyst(cb, 'CR_lumi_corr_161718', 'lnN', ch.SystMap()(1.02))
            #    cb.cp().AddSyst(cb, 'CR_lumi_corr_1718', 'lnN', ch.SystMap()(1.002))

            #cb.cp().AddSyst(cb, 'CR_xsec_tt', 'lnN', ch.SystMap('process')(['tt'], 1.044))
            #cb.cp().AddSyst(cb, 'CR_xsec_ttX', 'lnN', ch.SystMap('process')(['TTX'], 1.2))
            #cb.cp().AddSyst(cb, 'CR_xsec_vv', 'lnN', ch.SystMap('process')(['vv'], 1.1))
            #cb.cp().AddSyst(cb, 'CR_xsec_dy', 'lnN', ch.SystMap('process')(['DY'], 1.1))
            #cb.cp().AddSyst(cb, 'CR_xsec_wjets', 'lnN', ch.SystMap('process')(['wJets'], 1.1))
            #cb.cp().AddSyst(cb, 'CR_xsec_singleTop', 'lnN', ch.SystMap('process')(['singleTop'], 1.1))
            #cb.cp().AddSyst(cb, 'CR_xsec_Other', 'lnN', ch.SystMap('process')(['other'], 1.1))

        # Import shapes from ROOT file
        cb.cp().backgrounds().ExtractShapes(file, '$BIN/$PROCESS', '$BIN/$PROCESS__$SYSTEMATIC')
        cb.cp().signals().ExtractShapes(file, '$BIN/$PROCESS', '$BIN/$PROCESS__$SYSTEMATIC')

        #rebin = ch.AutoRebin().SetBinThreshold(50).SetBinUncertFraction(0.10).SetVerbosity(1)
        #rebin.Rebin(cb.cp(), cb)

        #AutoMCStat
        cb.SetAutoMCStats(cb, 0.1)

        output_prefix = 'TOP_LFV_%s_Discriminant_%s' % (signal, discriminantName)

        output_dir = os.path.join(options.output, '%s' % (signal))
        if not os.path.exists(output_dir):
            os.makedirs(output_dir)
        rel_root = os.path.relpath(os.path.abspath(os.getcwd()), os.path.abspath(output_dir))

        fake_mass = '125'

        # Write card
        datacard = os.path.join(output_dir, output_prefix + '.dat')
        cb.cp().mass([fake_mass, "*"]).WriteDatacard(os.path.join(output_dir, output_prefix + '.dat'), os.path.join(output_dir, output_prefix + '_shapes.root'))

        # Write small script to compute the limit
        workspace_file = os.path.basename(os.path.join(output_dir, output_prefix + '_combine_workspace.root'))
        blind_opt = '' if options.unblind else '--run blind '
        toy_opt = '' if options.unblind else '-t -1 '
        script = """#! /bin/bash

text2workspace.py {datacard} -m {fake_mass} -o {workspace_root}

# Run limit

echo combine -M AsymptoticLimits -n {name} {workspace_root} {blind_opt}#-v +2
combine -M AsymptoticLimits -n {name} {workspace_root} {blind_opt}--rMin -1 --rMax 1 --rAbsAcc 0.0000005 --cminDefaultMinimizerStrategy 0 #-v +2
#combine -M AsymptoticLimits -n {name} {workspace_root} --rMin -1 --rMax 1 --rAbsAcc 0.0000005 --cminDefaultMinimizerStrategy 0 #-v +2
#combine -M AsymptoticLimits -n {name} {workspace_root} --rMin -1 --rMax 1 --rAbsAcc 0.0000005 --cminDefaultMinimizerStrategy 0 --setParameters rate_misID=1.,rate_misID_tt=1. --setParameterRanges rate_misID=0.,2.:rate_misID_tt=0.,2. #-v +2
#combine -H AsymptoticLimits -M HybridNew -n {name} {workspace_root} --LHCmode LHC-limits --expectedFromGrid 0.5 #for ecpected, use 0.84 and 0.16

combine -M MultiDimFit {name}_combine_workspace.root -n .NLLScan {toy_opt}--rMin -0.5 --rMax 0.5 --algo grid --points 200
python3 {rel_root}/plot1DScan.py higgsCombine.NLLScan.MultiDimFit.mH120.root -o single_scan_{year}_{signal}
""".format(workspace_root=workspace_file, datacard=os.path.basename(datacard), name=output_prefix, fake_mass=fake_mass, year=options.dataYear, signal=signal, systematics=(0 if options.nosys else 1), blind_opt=blind_opt, toy_opt=toy_opt, rel_root=rel_root)
        script_file = os.path.join(output_dir, output_prefix + '_run_limits.sh')
        with open(script_file, 'w') as f:
            f.write(script)

        st = os.stat(script_file)
        os.chmod(script_file, st.st_mode | stat.S_IEXEC)


        # Write small script for impacts
        if options.unblind:
            script = """#! /bin/bash

# Run impacts
combineTool.py -M FastScan -w {name}_combine_workspace.root:w -o {name}_{year}_nll

combineTool.py -M Impacts -d {name}_combine_workspace.root -m 125 --doInitialFit --rMin -20 --rMax 20 -t -1
combineTool.py -M Impacts -d {name}_combine_workspace.root -m 125 --doFits --rMin -20 --rMax 20 -t -1 --parallel 50
combineTool.py -M Impacts -d {name}_combine_workspace.root -m 125 -o {name}_{year}_expected_impacts.json --rMin -20 --rMax 20 -t -1
plotImpacts.py -i {name}_{year}_expected_impacts.json -o {name}_{year}_expected_impacts --per-page 50

combineTool.py -M Impacts -d {name}_combine_workspace.root -m 125 --doInitialFit --rMin -20 --rMax 20
combineTool.py -M Impacts -d {name}_combine_workspace.root -m 125 --doFits --rMin -20 --rMax 20 --parallel 50
combineTool.py -M Impacts -d {name}_combine_workspace.root -m 125 -o {name}_{year}_impacts.json --rMin -20 --rMax 20
plotImpacts.py -i {name}_{year}_impacts.json -o {name}_{year}_impacts --per-page 50
""".format(workspace_root=workspace_file, datacard=os.path.basename(datacard), name=output_prefix, year=options.dataYear, fake_mass=fake_mass, systematics=(0 if options.nosys else 1))
        else:
            script = """#! /bin/bash

# Run expected impacts (blinded)
combineTool.py -M Impacts -d {name}_combine_workspace.root -m 125 --doInitialFit --rMin -20 --rMax 20 -t -1
combineTool.py -M Impacts -d {name}_combine_workspace.root -m 125 --doFits --rMin -20 --rMax 20 -t -1 --parallel 50
combineTool.py -M Impacts -d {name}_combine_workspace.root -m 125 -o {name}_{year}_expected_impacts.json --rMin -20 --rMax 20 -t -1
plotImpacts.py -i {name}_{year}_expected_impacts.json -o {name}_{year}_expected_impacts --per-page 50
""".format(workspace_root=workspace_file, datacard=os.path.basename(datacard), name=output_prefix, year=options.dataYear, fake_mass=fake_mass, systematics=(0 if options.nosys else 1))
        script_file = os.path.join(output_dir, output_prefix + '_run_impacts.sh')
        with open(script_file, 'w') as f:
            f.write(script)

        st = os.stat(script_file)
        os.chmod(script_file, st.st_mode | stat.S_IEXEC)

        # Write small script for postfit shapes
        if options.unblind:
            script = """#! /bin/bash

# Run postfit
echo combine -M FitDiagnostics {datacard} -n _{name}_postfit --saveNormalizations --saveShapes --saveWithUncertainties --preFitValue 0 --rMin -20 --rMax 20 -v 1
combine -M FitDiagnostics {datacard} -n _{name}_postfit --saveNormalizations --saveShapes --saveWithUncertainties --preFitValue 0 --rMin -20 --rMax 20 -v 1 #--plots
PostFitShapesFromWorkspace -w {name}_combine_workspace.root -d {datacard} -o postfit_shapes_{name}.root -f fitDiagnostics_{name}_postfit.root:fit_b --postfit --sampling
python3 {rel_root}/convertPostfitShapesForPlotIt.py -i postfit_shapes_{name}.root
{rel_root}/plotIt/plotIt -o postfit_shapes_TOP_LFV_forPlotIt {rel_root}/plotIt/configs/TOP-22-011/postfit_config_{year}.yml -y --allSig --selectSig {signal}
cd postfit_shapes_TOP_LFV_forPlotIt
mv DNN_logx_logy.pdf DNN_{signal}_{year}_logx_logy.pdf
mv DNN_logx_logy.png DNN_{signal}_{year}_logx_logy.png
""".format(workspace_root=workspace_file, datacard=os.path.basename(datacard), name=output_prefix, fake_mass=fake_mass, systematics=(0 if options.nosys else 1), year=options.dataYear, signal=signal, rel_root=rel_root)
        else:
            script = """#! /bin/bash

echo "[INFO] Blinded mode (--unblind not set); skipping observed FitDiagnostics postfit for {name}."
exit 0
""".format(name=output_prefix)
        script_file = os.path.join(output_dir, output_prefix + '_run_postfit.sh')
        with open(script_file, 'w') as f:
            f.write(script)

        st = os.stat(script_file)
        os.chmod(script_file, st.st_mode | stat.S_IEXEC)

def CMSNamingConvention(syst, options):
    syst_year = 'Y' + options.dataYear

    # Standardize versioned JES names so they match across eras (e.g. jesAbsolute_v12_ -> jesAbsolute)
    std_syst = syst
    for j in correlated_jes:
        if syst.startswith(j) and ('_v12_' in syst or '_v15_' in syst):
            std_syst = j
            break

    if syst in correlatedSys or std_syst in correlatedSys or any(syst.startswith(c) for c in ['pdf', 'mescale', 'renscale', 'facscale', 'btagSFbc_', 'btagSFlight_']):
        return std_syst
    elif options.dataYear in syst:
        return syst_year + '_' + syst
    else:
        return syst_year + '_' + syst

    # postfit fully uncorrelate unc
    #if syst not in correlatedSys:
    #    return 'CR_' + syst_year + '_' + syst
    #elif options.dataYear in syst:
    #    return 'CR_' + syst_year + '_' + syst
    #else:
    #    return 'CR_' + syst

if __name__ == '__main__':
    main()

