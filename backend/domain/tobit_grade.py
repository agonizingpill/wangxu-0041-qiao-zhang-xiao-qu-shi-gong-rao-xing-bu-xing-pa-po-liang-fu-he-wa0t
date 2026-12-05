"""Fit a right-censored normal regression and infer rise above the meter ceiling."""
import numpy as np
from scipy.optimize import minimize
from scipy.special import log_ndtr
from scipy.stats import norm

from core.errors import DomainError

from domain.walk_legs import CAP_CM


def fit(rows):
    x = np.array([r["expected_prior_cm"] for r in rows])/100
    y = np.array([r["observed_cm"] for r in rows])/100
    censored = np.array([r["right_censored"] for r in rows])
    if len(rows)<12 or int(censored.sum())<2 or int((~censored).sum())<6:
        raise DomainError(409,"Scale fit needs uncensored and clipped calibration walk observations")

    def negative_log_likelihood(params):
        shift,slope,log_sigma = params
        mu = shift+slope*x
        sigma = np.exp(log_sigma)
        residual = (y[~censored]-mu[~censored])/sigma
        tail = log_ndtr((mu[censored]-y[censored])/sigma)
        return float(np.sum(.5*residual**2+log_sigma)-tail.sum())

    fitted = minimize(negative_log_likelihood,[.2,1,-.7],method="L-BFGS-B",
                      bounds=[(-5,5),(.02,2.5),(-3.2,2.3)])
    if not fitted.success:
        raise DomainError(409,"Clipped grade history did not converge to a usable fit")
    shift,slope,log_sigma = map(float,fitted.x)
    return shift,slope,float(np.exp(log_sigma))


def censored_rise(model, prior_cm, limit_cm):
    shift,slope,sigma = model
    mu = shift+slope*prior_cm/100
    z = (CAP_CM/100-mu)/sigma
    tail_expectation = mu+sigma*np.exp(norm.logpdf(z)-norm.logsf(z))
    return min(limit_cm, max(CAP_CM, round(100*float(tail_expectation))))
