import os, sys, json, argparse
import pandas as pd
from ROOT import *
from subprocess import call

parser = argparse.ArgumentParser(description='Gather failed MultiDimFit nuisance parameter fits.')
parser.add_argument('datacard_folder', help='Folder containing signal subfolders')
parser.add_argument('--unblind', dest='unblind', action='store_true', default=False, help='Also check unblinded observed impacts.')
options = parser.parse_args()

current_dir = os.getcwd()
datacard_path = options.datacard_folder

signal_folders = [folder for folder in os.listdir(datacard_path) if os.path.isdir(os.path.join(datacard_path, folder))]
print(signal_folders)
if not signal_folders:
    print ("[ERROR] Found no signal directory inside %s"%datacard_path)
for signal_folder in signal_folders:
    out_str = ''
    out_str_exp = ''
    os.chdir(os.path.join(datacard_path, signal_folder))
    nll_files = [nll_file for nll_file in os.listdir(".") if nll_file.endswith('nll.root')]
    exp_json_files = [f for f in os.listdir(".") if f.endswith('_expected_impacts.json')]
    if options.unblind and not nll_files:
        print ("[ERROR] Found no nll root files in directory %s"%os.path.join(datacard_path, signal_folder))
    if not nll_files and not exp_json_files:
        print ("[ERROR] Found no nll root or expected impacts json files in directory %s"%os.path.join(datacard_path, signal_folder))
    prefixes = [f.replace('_nll.root', '') for f in nll_files] if nll_files else [f.replace('_expected_impacts.json', '') for f in exp_json_files]
    for prefix in prefixes:
        nll_file = prefix + '_nll.root'
        try:
            impact_json = prefix + '_impacts.json'
            impact_json_exp = prefix + '_expected_impacts.json'

            if os.path.isfile(nll_file):
                ref_file = nll_file
                f_nll = TFile.Open(nll_file, 'READ')
                nll_list = [l.GetName() for l in f_nll.GetListOfKeys() if not any(der in l.GetName() for der in ['_d1', '_d2'])]
                if 'r' in nll_list: nll_list.remove('r')
                f_nll.Close()
            else:
                ws_cands = [prefix + '_combine_workspace.root', prefix.rsplit('_', 1)[0] + '_combine_workspace.root']
                ws_file = next((c for c in ws_cands if os.path.isfile(c)), None)
                if not ws_file:
                    print ("[ERROR] Missing workspace file for expected impact " + prefix)
                    out_str_exp += "[ERROR] Missing workspace file for expected impact " + prefix + '\n'
                    continue
                ref_file = ws_file
                f_ws = TFile.Open(ws_file, 'READ')
                w = f_ws.Get('w')
                nuis_set = w.set('nuisanceParameters') or (w.obj('ModelConfig').GetNuisanceParameters() if w.obj('ModelConfig') else None)
                if not nuis_set:
                    f_ws.Close()
                    raise RuntimeError("Nuisance parameter set not found in " + ws_file)
                nll_list = []
                it = nuis_set.createIterator()
                var = it.Next()
                while var:
                    nll_list.append(var.GetName())
                    var = it.Next()
                f_ws.Close()

            if os.path.isfile(impact_json_exp):
                print ("Comparing " + ref_file + " and " + impact_json_exp)
                out_str_exp += "Comparing " + ref_file + " and " + impact_json_exp + '\n'
            else:
                print ("[ERROR] One of file missing in expected impact " + prefix)
                out_str_exp += "[ERROR] One of file missing in expected impact " + prefix + '\n'

            with open(impact_json_exp) as jsonfile_exp:
                data = json.load(jsonfile_exp)
            df_exp = pd.DataFrame.from_dict(data['params'], orient='columns')
            impact_list_exp = [str(row) for row in df_exp['name']] if not df_exp.empty else []

            filtered_exp = [i for i in nll_list if not i in impact_list_exp]
            out_str_exp += str(filtered_exp) + '\n'

            if options.unblind:
                if os.path.isfile(nll_file) and os.path.isfile(impact_json):
                    print ("Comparing " + nll_file + " and " + impact_json)
                    out_str += "Comparing " + nll_file + " and " + impact_json + '\n'
                else:
                    print ("[ERROR] One of file missing in impact " + prefix)
                    out_str += "[ERROR] One of file missing in impact " + prefix + '\n'

                with open(impact_json) as jsonfile:
                    data = json.load(jsonfile)
                df = pd.DataFrame.from_dict(data['params'], orient='columns')
                impact_list = [str(row) for row in df['name']] if not df.empty else []

                filtered = [i for i in nll_list if not i in impact_list]
                out_str += str(filtered) + '\n'
        except Exception as e:
            print ("[ERROR] Failed processing %s in %s: %s" % (prefix, signal_folder, e))

    out_name_exp = 'TOP_LFV_' + signal_folder + '_Discriminant_DNN_' + signal_folder + '_Impact_expected_MultiDimFit_Failed.txt'
    print ("Log: ", os.path.join(datacard_path, signal_folder, out_name_exp))
    out_file_exp = open(out_name_exp ,'w')
    print (out_str_exp, file=out_file_exp)
    out_file_exp.close()

    if options.unblind:
        out_name = 'TOP_LFV_' + signal_folder + '_Discriminant_DNN_' + signal_folder + '_Impact_MultiDimFit_Failed.txt'
        print ("Log: ", os.path.join(datacard_path, signal_folder, out_name))
        out_file = open(out_name ,'w')
        print (out_str, file=out_file)
        out_file.close()

    os.chdir(current_dir)
