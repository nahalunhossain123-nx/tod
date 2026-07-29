import os
from dotenv import load_dotenv

load_dotenv()

# CapSolver Configuration
CAPSOLVER_API_KEY = "CAP-7E3391160BFD603C039CFD3F13E0CFFF204C95F3ECB36D2567D556F365D6AF5C"

# Proxy Configuration
PROXY = "942fd9a198553847cf8a__cr.ly:1f54ed1d3311298f@gw.dataimpulse.com:823"

# B2C Configuration
B2C_TENANT = "d8afef6e-b6f7-42c8-8de0-b32127672088"
B2C_POLICY = "B2C_1A_Signup_Signin_OnBoarding"
B2C_CLIENT_ID = "1c1e4761-b9d4-4cfa-a4e4-5063e6d501a7"
REDIRECT_URI = "https://www.tod.tv/auth/sign-in"
RECAPTCHA_SITE_KEY = "6Ld1iIYsAAAAAGwY1m-NC_i8d6RF8G2d1f6bPRaL"

# User Agent
ANDROID_USER_AGENT = "Mozilla/5.0 (Linux; Android 13; SM-G998B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.6099.230 Mobile Safari/537.36"

# Debug Settings - Optimized for Termux
DEBUG = True
SAVE_HTML = False  # Disable HTML saving in Termux to save storage
