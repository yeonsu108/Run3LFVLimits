import os, sys
import numpy as np
import statsmodels.api as sm
from statsmodels.nonparametric.kde import KDEUnivariate
import ROOT
from ROOT import *


def smoothing(hin, hnom):

    htmp = hin.Clone()
    htmp.SetDirectory(0)
    htmp.Divide(hnom)

    x_vals = np.arange(htmp.GetNbinsX())
    y_vals = np.zeros(htmp.GetNbinsX())

    for i in range(htmp.GetNbinsX()):
        y_vals[i] = htmp.GetBinContent(i+1)

    #local linear regression (locally weighted polynomial regression)
    lowess = sm.nonparametric.lowess
    smoothed_vals = np.zeros(y_vals.shape)
    smoothed_vals = lowess(y_vals, x_vals, frac=1./3, return_sorted=False)

    #print y_vals
    ##averaging smoothign
    #for i in range(htmp.GetNbinsX()):
    #  if i == 0: y_vals[i] = htmp.GetBinContent(i+1)
    #  elif i > 0 and i < htmp.GetNbinsX() - 1: y_vals[i] = (htmp.GetBinContent(i) + htmp.GetBinContent(i+1) + htmp.GetBinContent(i+2))/3
    #  elif i == htmp.GetNbinsX() - 1: y_vals[i] = (htmp.GetBinContent(i) + htmp.GetBinContent(i+1))/2

    #def kde_statsmodels_u(x, x_grid, bandwidth=0.2, **kwargs):
    #    """Univariate Kernel Density Estimation with Statsmodels"""
    #    kde = KDEUnivariate(x)
    #    kde.fit(bw=bandwidth, **kwargs)
    #    return kde.evaluate(x_grid)

    #print y_vals
    #smoothed_vals = kde_statsmodels_u(y_vals, x_vals, bandwidth=1.0)
    #print "smooth:", smoothed_vals


    for x_position in x_vals:
        hin.SetBinContent(int(x_position+1), max(0, smoothed_vals[x_position]*hnom.GetBinContent(int(x_position+1))))
        #hin.SetBinContent(x_position+1, max(0, y_vals[x_position]*hnom.GetBinContent(x_position+1)))
        #hin.SetBinContent(x_position+1, max(0, smoothed_vals[x_position]*hnom.GetBinContent(x_position+1)))

    return hin


def symmetrize(var, var_opp, nom):
    if not var or not var_opp or not nom:
        msg = "[ERROR] symmetrize: received null histogram (var=%r, var_opp=%r, nom=%r)" % (var, var_opp, nom)
        print(msg)
        raise ValueError(msg)

    nbins = var.GetNbinsX()
    if var_opp.GetNbinsX() != nbins or nom.GetNbinsX() != nbins:
        msg = "[ERROR] symmetrize: bin count mismatch (var=%d, var_opp=%d, nom=%d)" % (
            nbins, var_opp.GetNbinsX(), nom.GetNbinsX()
        )
        print(msg)
        raise ValueError(msg)

    # Clone `var` so calling symmetrize(hist_up, hist_dn, h_nom) does not
    # mutate `hist_up` before the subsequent symmetrize(hist_dn, hist_up, h_nom) call.
    out = var.Clone()
    out.SetDirectory(0)

    for xbin in range(nbins):
        if xbin == 0: continue #test: skip first bin
        b = xbin + 1
        nom_val = nom.GetBinContent(b)
        if nom_val <= 0.:
            continue

        var_val = var.GetBinContent(b)
        opp_val = var_opp.GetBinContent(b)

        diff = abs(nom_val - var_val) + abs(nom_val - opp_val)
        half_diff = min(diff / 2., 0.2 * nom_val)

        if var_val > opp_val or (var_val == opp_val and var.GetName().endswith('Up')):
            out.SetBinContent(b, nom_val + half_diff)
        else:
            out.SetBinContent(b, nom_val - half_diff)

    return out

