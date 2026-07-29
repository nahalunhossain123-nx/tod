#!/usr/bin/env python3
"""
TOD OTP Sender - Termux Version
Optimized for Android Termux environment
"""

import requests
import json
import time
import uuid
import base64
import re
import logging
from urllib.parse import urlparse, parse_qs, urlencode, urljoin
from typing import Dict, Optional, Tuple
from datetime import datetime
import os
import sys

# Try to import colorama, fallback if not available
try:
    from colorama import init, Fore, Style, Back
    init(autoreset=True)
except ImportError:
    # Fallback for colorama
    class Fore:
        RED = '\033[91m'
        GREEN = '\033[92m'
        YELLOW = '\033[93m'
        BLUE = '\033[94m'
        MAGENTA = '\033[95m'
        CYAN = '\033[96m'
        WHITE = '\033[97m'
        RESET = '\033[0m'
    
    class Style:
        BRIGHT = ''
        RESET_ALL = '\033[0m'
    
    class Back:
        pass
    
    def init(autoreset=True):
        pass

# Import config
from config import *

# Setup logging for Termux
LOG_FILE = os.path.join(os.path.expanduser('~'), 'tod_debug.log')

if DEBUG:
    logging.basicConfig(
        level=logging.DEBUG,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(LOG_FILE),
            logging.StreamHandler()
        ]
    )
    logger = logging.getLogger(__name__)
else:
    logger = logging.getLogger(__name__)
    logger.setLevel(logging.WARNING)

class ColorPrint:
    """Helper class for colored printing with Termux support"""
    
    @staticmethod
    def step(msg):
        print(f"{Fore.CYAN}{Style.BRIGHT}[STEP] {msg}")
    
    @staticmethod
    def success(msg):
        print(f"{Fore.GREEN}{Style.BRIGHT}[✓] {msg}")
    
    @staticmethod
    def error(msg):
        print(f"{Fore.RED}{Style.BRIGHT}[✗] {msg}")
    
    @staticmethod
    def info(msg):
        print(f"{Fore.YELLOW}[i] {msg}")
    
    @staticmethod
    def debug(msg):
        if DEBUG:
            print(f"{Fore.MAGENTA}[DEBUG] {msg}")
    
    @staticmethod
    def raw(msg):
        print(msg)
    
    @staticmethod
    def header(msg):
        print(f"\n{Fore.BLUE}{Style.BRIGHT}{'='*60}")
        print(f"{Fore.BLUE}{Style.BRIGHT} {msg}")
        print(f"{Fore.BLUE}{Style.BRIGHT}{'='*60}\n")

class TODOTPSender:
    def __init__(self, debug: bool = DEBUG):
        self.debug = debug
        self.session = self._create_session()
        self.base_url = f"https://my2.tod.tv/{B2C_TENANT}"
        self.tod_base = "https://www.tod.tv"
        self.captcha_tokens_used = []
        self.phone = None
        self.tx = None
        self.csrf_token = None
        
        ColorPrint.header("🚀 TOD OTP Sender - Termux Edition")
        if debug:
            ColorPrint.info(f"Debug mode: ON")
            ColorPrint.info(f"Log file: {LOG_FILE}")
            ColorPrint.info(f"Proxy: {PROXY.split('@')[1] if '@' in PROXY else PROXY}")
            ColorPrint.info(f"User-Agent: {ANDROID_USER_AGENT[:50]}...")
    
    def _create_session(self) -> requests.Session:
        """Create HTTP session with proxy and headers"""
        session = requests.Session()
        
        # Setup proxy
        proxy_parts = PROXY.split('@')
        if len(proxy_parts) == 2:
            auth_host = proxy_parts[0]
            host = proxy_parts[1]
            
            proxy_url = f"http://{auth_host}@{host}"
            session.proxies = {
                'http': proxy_url,
                'https': proxy_url
            }
            ColorPrint.debug(f"Proxy configured: {host}")
        
        # Setup headers
        session.headers.update({
            'User-Agent': ANDROID_USER_AGENT,
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
            'Accept-Encoding': 'gzip, deflate, br',
            'DNT': '1',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
            'Sec-Fetch-Dest': 'document',
            'Sec-Fetch-Mode': 'navigate',
            'Sec-Fetch-Site': 'none',
            'Sec-Fetch-User': '?1'
        })
        
        return session
    
    def _save_html(self, html: str, prefix: str):
        """Save HTML for debugging - disabled in Termux by default"""
        if not SAVE_HTML:
            return
        
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f"debug_{prefix}_{timestamp}.html"
        
        try:
            with open(filename, 'w', encoding='utf-8') as f:
                f.write(html)
            ColorPrint.debug(f"Saved HTML to: {filename}")
        except Exception as e:
            ColorPrint.debug(f"Failed to save HTML: {e}")
    
    def _get_csrf_from_cookie(self) -> Optional[str]:
        """Get CSRF token from cookie"""
        cookies = self.session.cookies.get_dict()
        
        # Check for x-ms-cpim-csrf cookie
        csrf_cookie = cookies.get('x-ms-cpim-csrf')
        if csrf_cookie:
            ColorPrint.debug(f"Found CSRF in cookie: {csrf_cookie[:30]}...")
            return csrf_cookie
        
        # Check other possible cookie names
        for cookie_name in ['x-csrf-token', 'csrf', 'CSRF-TOKEN']:
            if cookie_name in cookies:
                ColorPrint.debug(f"Found CSRF in cookie '{cookie_name}': {cookies[cookie_name][:30]}...")
                return cookies[cookie_name]
        
        return None
    
    def _get_tx_from_cookie(self) -> Optional[str]:
        """Extract real tx from cookies"""
        tx_cookie = self.session.cookies.get('x-ms-cpim-trans')
        if tx_cookie:
            try:
                decoded = base64.b64decode(tx_cookie).decode('utf-8')
                tx_data = json.loads(decoded)
                if 'T_DIC' in tx_data and len(tx_data['T_DIC']) > 0:
                    tid = tx_data['T_DIC'][0].get('I')
                    if tid:
                        return f"StateProperties={base64.b64encode(json.dumps({'TID': tid}).encode()).decode()}"
            except:
                pass
        return None
    
    def _parse_b2c_page(self, html: str, url: str) -> Dict:
        """Parse B2C page to extract CSRF, tx, and other parameters"""
        ColorPrint.debug("Parsing B2C page...")
        
        result = {
            'csrf_token': None,
            'tx': None,
            'form_action': None,
            'fields': {}
        }
        
        # FIRST: Try to get CSRF from cookie
        csrf_cookie = self._get_csrf_from_cookie()
        if csrf_cookie:
            result['csrf_token'] = csrf_cookie
            ColorPrint.debug(f"Using CSRF from cookie: {csrf_cookie[:30]}...")
        
        # Try to get tx from URL
        parsed = urlparse(url)
        query_params = parse_qs(parsed.query)
        
        tx_param = query_params.get('tx', [None])[0]
        if tx_param:
            result['tx'] = tx_param
            ColorPrint.debug(f"Found tx in URL: {tx_param[:50]}...")
        
        # Try to get csrf from URL (if not in cookie)
        if not result['csrf_token']:
            csrf_param = query_params.get('csrf_token', [None])[0]
            if csrf_param:
                result['csrf_token'] = csrf_param
                ColorPrint.debug(f"Found csrf in URL: {csrf_param[:50]}...")
        
        # If not in cookie or URL, try HTML
        if not result['csrf_token']:
            # Look for csrf in meta tags
            csrf_meta = re.search(r'<meta\s+name=["\']csrf["\']\s+content=["\']([^"\']+)["\']', html, re.I)
            if csrf_meta:
                result['csrf_token'] = csrf_meta.group(1)
                ColorPrint.debug("Found csrf in meta tag")
        
        if not result['csrf_token']:
            # Look for csrf in hidden inputs
            csrf_input = re.search(r'<input\s+type=["\']hidden["\']\s+name=["\']csrf_token["\']\s+value=["\']([^"\']+)["\']', html, re.I)
            if csrf_input:
                result['csrf_token'] = csrf_input.group(1)
                ColorPrint.debug("Found csrf in hidden input")
        
        # Look for form action
        form_match = re.search(r'<form[^>]*action=["\']([^"\']+)["\'][^>]*>', html, re.I)
        if form_match:
            result['form_action'] = form_match.group(1)
            ColorPrint.debug(f"Found form action: {result['form_action'][:100]}...")
        
        # Look for SA_FIELDS (B2C configuration)
        sa_match = re.search(r'var\s+SA_FIELDS\s*=\s*({[^;]+});', html)
        if sa_match:
            try:
                sa_fields = json.loads(sa_match.group(1))
                result['sa_fields'] = sa_fields
                ColorPrint.debug("Found SA_FIELDS configuration")
                
                # Extract field configurations
                if 'AttributeFields' in sa_fields:
                    for field in sa_fields['AttributeFields']:
                        if 'CONTROL_CLAIM' in field:
                            claim = field['CONTROL_CLAIM']
                            result['fields'][claim] = field
                
                # Check for display control (OTP)
                if 'DisplayControlFields' in sa_fields:
                    result['display_controls'] = sa_fields['DisplayControlFields']
                    
            except json.JSONDecodeError:
                ColorPrint.debug("Failed to parse SA_FIELDS as JSON")
        
        # If still no tx, try to find in HTML
        if not result['tx']:
            tx_script = re.search(r'tx\s*=\s*["\']([^"\']+)["\']', html)
            if tx_script:
                result['tx'] = tx_script.group(1)
                ColorPrint.debug("Found tx in script tag")
        
        # If still no tx, try looking for StateProperties
        if not result['tx']:
            state_match = re.search(r'StateProperties=([^&\s"\']+)', html)
            if state_match:
                result['tx'] = f"StateProperties={state_match.group(1)}"
                ColorPrint.debug("Found StateProperties in HTML")
        
        # If still no tx, try from cookies
        if not result['tx']:
            tx_from_cookie = self._get_tx_from_cookie()
            if tx_from_cookie:
                result['tx'] = tx_from_cookie
                ColorPrint.debug("Found tx from cookie")
        
        return result
    
    def load_tod_page(self) -> Dict:
        """Step 0: Load the initial TOD page to get cookies and state"""
        ColorPrint.step("Loading TOD onboarding page...")
        
        url = f"{self.tod_base}/en/new-onboarding-v2"
        
        try:
            response = self.session.get(url, timeout=30)
            
            if self.debug:
                ColorPrint.debug(f"Status: {response.status_code}")
                ColorPrint.debug(f"Cookies: {dict(response.cookies)}")
            
            if response.status_code != 200:
                ColorPrint.debug(f"TOD page returned {response.status_code}, continuing anyway...")
            
            # Save HTML
            self._save_html(response.text, "tod_page")
            
            # Look for any state/configuration
            page_data = {
                'cookies': dict(response.cookies),
                'csrf': self._get_csrf_from_cookie()
            }
            
            ColorPrint.success("TOD page loaded")
            return page_data
            
        except Exception as e:
            ColorPrint.error(f"Failed to load TOD page: {e}")
            # Continue anyway - B2C will work without TOD page
            return {'cookies': {}, 'csrf': None}
    
    def initialize_session(self, phone: str) -> Dict:
        """Step 1: Initialize B2C session"""
        ColorPrint.step("Initializing B2C session...")
        
        self.phone = phone
        
        # First load TOD page to get base cookies
        tod_data = self.load_tod_page()
        
        # Generate nonce
        timestamp = int(time.time() * 1000)
        random_part = base64.b64encode(uuid.uuid4().bytes[:8]).decode('ascii').rstrip('=')
        nonce = f"{timestamp}.{random_part}"
        
        # Generate state
        state_data = {
            "locale": "en",
            "appRedirectUri": "/en/new-onboarding-v2",
            "loginMode": "OTP"
        }
        state = base64.b64encode(json.dumps(state_data).encode()).decode('ascii')
        
        # Device ID
        device_id = str(uuid.uuid4())
        
        params = {
            'client_id': B2C_CLIENT_ID,
            'p': B2C_POLICY,
            'signin': B2C_POLICY,
            'register': B2C_POLICY,
            'reset': 'B2C_1A_PASSWORDRESET_ONBOARDING',
            'region': 'MENA',
            'country': 'GB',
            'redirect_uri': REDIRECT_URI,
            'scope': 'openid profile offline_access',
            'response_type': 'code id_token',
            'response_mode': 'query',
            'loginName': phone,
            'prompt': 'login',
            'nonce': nonce,
            'state': state,
            'uiw': 'true',
            'DeviceType': 'phone',
            'Manufacturer': 'Samsung',
            'OsVersion': 'Android 13',
            'Model': 'SM-G998B',
            'DeviceId': device_id,
            'DeviceName': 'Samsung-Galaxy-S21',
            'OsType': 'android'
        }
        
        url = f"{self.base_url}/oauth2/v2.0/authorize"
        
        ColorPrint.debug(f"Authorize URL: {url}")
        ColorPrint.debug(f"Phone: {phone}")
        ColorPrint.debug(f"Nonce: {nonce}")
        ColorPrint.debug(f"State: {state[:50]}...")
        
        try:
            response = self.session.get(url, params=params, allow_redirects=True, timeout=30)
            
            if self.debug:
                ColorPrint.debug(f"Status Code: {response.status_code}")
                ColorPrint.debug(f"Final URL: {response.url}")
                ColorPrint.debug(f"Cookies: {dict(response.cookies)}")
                ColorPrint.debug(f"Content Length: {len(response.text)}")
            
            if response.status_code != 200:
                raise Exception(f"Failed to initialize session: HTTP {response.status_code}")
            
            # Save HTML for debugging
            self._save_html(response.text, "init_session")
            
            # Parse page
            page_data = self._parse_b2c_page(response.text, response.url)
            
            # Add phone to result
            page_data['phone'] = phone
            page_data['session_cookies'] = dict(response.cookies)
            page_data['page_url'] = response.url
            
            # FINAL CHECK: If we still don't have CSRF, try one more time
            if not page_data['csrf_token']:
                # Try to get from cookie one more time
                csrf_cookie = self._get_csrf_from_cookie()
                if csrf_cookie:
                    page_data['csrf_token'] = csrf_cookie
                    ColorPrint.debug(f"Found CSRF from cookie on retry: {csrf_cookie[:30]}...")
            
            if page_data['csrf_token']:
                self.csrf_token = page_data['csrf_token']
                self.tx = page_data['tx']
                
                ColorPrint.success(f"Session initialized successfully")
                ColorPrint.info(f"CSRF Token: {page_data['csrf_token'][:30]}...")
                ColorPrint.info(f"Tx Token: {page_data['tx'][:30] if page_data['tx'] else 'Not found'}...")
                return page_data
            else:
                # Dump all cookies for debugging
                ColorPrint.debug(f"All cookies: {dict(self.session.cookies)}")
                raise Exception("Failed to find CSRF token in response or cookies")
                
        except requests.exceptions.RequestException as e:
            ColorPrint.error(f"Request failed: {e}")
            raise
    
    def solve_captcha(self) -> str:
        """Step 2: Solve reCAPTCHA Enterprise via CapSolver with proxy"""
        ColorPrint.step("Solving reCAPTCHA via CapSolver...")
        
        # Show progress indicator for Termux
        print(f"{Fore.CYAN}⏳ Solving captcha (this may take 20-45 seconds)...{Style.RESET_ALL}")
        
        # Create task with proxy (REQUIRED for Enterprise)
        task_data = {
            "clientKey": CAPSOLVER_API_KEY,
            "task": {
                "type": "ReCaptchaV2EnterpriseTask",
                "websiteURL": "https://my2.tod.tv",
                "websiteKey": RECAPTCHA_SITE_KEY,
                "isInvisible": False,
                "proxy": PROXY
            }
        }
        
        if self.debug:
            ColorPrint.debug(f"CapSolver Task: {json.dumps(task_data, indent=2)[:500]}...")
        
        try:
            # Create task
            create_response = requests.post(
                "https://api.capsolver.com/createTask",
                json=task_data,
                timeout=30
            )
            
            if self.debug:
                ColorPrint.debug(f"Create Response: {create_response.text[:200]}")
            
            if create_response.status_code != 200:
                raise Exception(f"CapSolver API error: HTTP {create_response.status_code} - {create_response.text}")
            
            task_result = create_response.json()
            
            if task_result.get('errorId') != 0:
                raise Exception(f"CapSolver error: {task_result.get('errorDescription', 'Unknown error')}")
            
            task_id = task_result.get('taskId')
            ColorPrint.info(f"CapSolver Task ID: {task_id}")
            
            # Wait for solution with progress
            spinner = ['⠋', '⠙', '⠹', '⠸', '⠼', '⠴', '⠦', '⠧', '⠇', '⠏']
            max_attempts = 30
            for attempt in range(max_attempts):
                time.sleep(2)
                
                # Show spinner
                spin_idx = attempt % len(spinner)
                print(f"\r{Fore.CYAN}⏳ {spinner[spin_idx]} Solving captcha... {attempt * 2}s elapsed{Style.RESET_ALL}", end='', flush=True)
                
                result_response = requests.post(
                    "https://api.capsolver.com/getTaskResult",
                    json={
                        "clientKey": CAPSOLVER_API_KEY,
                        "taskId": task_id
                    },
                    timeout=30
                )
                
                if result_response.status_code != 200:
                    ColorPrint.debug(f"Get result failed: {result_response.status_code}")
                    continue
                
                result = result_response.json()
                
                if result.get('status') == 'ready':
                    print()  # New line after spinner
                    token = result.get('solution', {}).get('gRecaptchaResponse')
                    if token:
                        ColorPrint.success(f"Captcha solved successfully!")
                        ColorPrint.debug(f"Token: {token[:50]}...")
                        self.captcha_tokens_used.append(token)
                        return token
                    else:
                        raise Exception("Token not found in solution")
                
                elif result.get('status') == 'failed':
                    print()  # New line after spinner
                    raise Exception(f"Captcha solving failed: {result.get('errorDescription', 'Unknown error')}")
            
            print()  # New line after spinner
            raise Exception("Timeout waiting for captcha solution (30 attempts)")
            
        except requests.exceptions.RequestException as e:
            ColorPrint.error(f"CapSolver request failed: {e}")
            raise
    
    def submit_signup_form(self, phone: str, name: str, captcha_token: str, 
                          csrf_token: str, tx: str) -> Dict:
        """Step 3: Submit the signup form"""
        ColorPrint.step("Submitting signup form...")
        
        # Fix tx if placeholder
        if tx == '+t.transId+' or tx == '+t.transId+':
            real_tx = self._get_tx_from_cookie()
            if real_tx:
                tx = real_tx
                ColorPrint.debug(f"Using recovered tx for submit: {tx[:50]}...")
        
        url = f"{self.base_url}/{B2C_POLICY}/SelfAsserted"
        
        params = {
            'tx': tx,
            'p': B2C_POLICY
        }
        
        data = {
            'signInName': phone,
            'displayName': name,
            'extension_termsOfUse': 'true',
            'extension_MarketingPermissionText': 'Yes, I would like to receive TOD updates and offers via email, SMS, and WhatsApp.',
            'extension_TermsConditionsPermissionText': '',
            'g-recaptcha-response': captcha_token
        }
        
        headers = {
            'x-csrf-token': csrf_token,
            'Content-Type': 'application/x-www-form-urlencoded',
            'Origin': 'https://my2.tod.tv',
            'Referer': f"{self.base_url}/oauth2/v2.0/authorize?p={B2C_POLICY}",
            'Accept': 'application/json, text/plain, */*',
            'X-Requested-With': 'XMLHttpRequest'
        }
        
        if self.debug:
            ColorPrint.debug(f"Submit URL: {url}")
            ColorPrint.debug(f"CSRF: {csrf_token[:30]}...")
            ColorPrint.debug(f"Phone: {phone}")
            ColorPrint.debug(f"Name: {name}")
            ColorPrint.debug(f"Data: {data}")
        
        try:
            response = self.session.post(url, params=params, data=data, headers=headers, timeout=30)
            
            if self.debug:
                ColorPrint.debug(f"Status: {response.status_code}")
                ColorPrint.debug(f"Response: {response.text[:200]}")
            
            if response.status_code != 200:
                raise Exception(f"Form submission failed: HTTP {response.status_code} - {response.text}")
            
            # Handle case where response has multiple JSON objects concatenated
            response_text = response.text.strip()
            
            # Parse ALL JSON objects in the response
            results = []
            brace_count = 0
            start_pos = 0
            
            for i, char in enumerate(response_text):
                if char == '{':
                    if brace_count == 0:
                        start_pos = i
                    brace_count += 1
                elif char == '}':
                    brace_count -= 1
                    if brace_count == 0:
                        # Found a complete JSON object
                        json_str = response_text[start_pos:i+1]
                        try:
                            obj = json.loads(json_str)
                            results.append(obj)
                            ColorPrint.debug(f"Parsed JSON: {obj}")
                        except json.JSONDecodeError:
                            ColorPrint.debug(f"Failed to parse: {json_str[:50]}...")
            
            if not results:
                raise Exception(f"No valid JSON found in response: {response_text[:200]}")
            
            # Look for a success response (status 200)
            success_result = None
            for result in results:
                if result.get('status') == '200':
                    success_result = result
                    break
            
            if success_result:
                ColorPrint.success("Form submitted successfully!")
                return success_result
            else:
                # If we got a 400, it might be because the phone number already exists
                first_result = results[0] if results else {}
                ColorPrint.info(f"Response: {first_result}")
                
                # Check if it's a duplicate phone number error
                error_msg = json.dumps(first_result).lower()
                if 'already exists' in error_msg or 'already used' in error_msg or 'exists' in error_msg:
                    ColorPrint.info("Phone number may already be registered. Trying OTP login flow...")
                    return {'status': '200', 'is_login_flow': True}
                
                raise Exception(f"Form submission failed: {first_result}")
                
        except json.JSONDecodeError as e:
            ColorPrint.debug(f"JSON parse error: {e}")
            self._save_html(response.text, "submit_form_html")
            raise Exception(f"Unexpected response format: {response.text[:200]}")
        except requests.exceptions.RequestException as e:
            ColorPrint.error(f"Request failed: {e}")
            raise
    
    def confirm_self_asserted(self, csrf_token: str, tx: str, phone: str) -> Tuple[str, str]:
        """Step 4: Confirm the self-asserted step - MUST use the correct URL path"""
        ColorPrint.step("Confirming form submission...")
        
        # Fix tx if placeholder
        if tx == '+t.transId+' or tx == '+t.transId+':
            real_tx = self._get_tx_from_cookie()
            if real_tx:
                tx = real_tx
                ColorPrint.debug(f"Using recovered tx for confirm: {tx[:50]}...")
        
        # CRITICAL: The URL must include the policy name before /api
        # From HAR: /{policy}/api/SelfAsserted/confirmed
        url = f"{self.base_url}/{B2C_POLICY}/api/SelfAsserted/confirmed"
        
        # Build diags with proper format
        diags = {
            "pageViewId": str(uuid.uuid4()),
            "pageId": "SelfAsserted",
            "trace": [
                {"ac": "T002", "acST": int(time.time()), "acD": 0}
            ]
        }
        
        params = {
            'csrf_token': csrf_token,
            'tx': tx,
            'p': B2C_POLICY,
            'diags': json.dumps(diags)
        }
        
        headers = {
            'x-csrf-token': csrf_token,
            'Referer': f"{self.base_url}/{B2C_POLICY}/SelfAsserted",
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Cache-Control': 'no-cache'
        }
        
        if self.debug:
            ColorPrint.debug(f"Confirm URL: {url}")
            ColorPrint.debug(f"CSRF: {csrf_token[:30]}...")
            ColorPrint.debug(f"TX: {tx[:50]}...")
            ColorPrint.debug(f"Phone: {phone}")
        
        try:
            response = self.session.get(url, params=params, headers=headers, allow_redirects=True, timeout=30)
            
            if self.debug:
                ColorPrint.debug(f"Status: {response.status_code}")
                ColorPrint.debug(f"Response length: {len(response.text)}")
                ColorPrint.debug(f"Response preview: {response.text[:500]}")
            
            if response.status_code != 200:
                raise Exception(f"Confirmation failed: HTTP {response.status_code} - {response.text}")
            
            # Save HTML for debugging
            self._save_html(response.text, "confirm_page")
            
            # Check if response contains OTP elements
            if 'SendCode' in response.text or 'SA_FIELDS' in response.text:
                ColorPrint.success("Form confirmed successfully!")
                return csrf_token, response.text
            
            # If response is JSON error, try to extract meaning
            if response.text.startswith('{'):
                try:
                    result = json.loads(response.text)
                    ColorPrint.debug(f"Confirm response: {result}")
                except:
                    pass
            
            # Even if we get an error, the phone might still be stored
            return csrf_token, response.text
            
        except requests.exceptions.RequestException as e:
            ColorPrint.error(f"Request failed: {e}")
            raise
    
    def _extract_send_code_url(self, html: str) -> Optional[str]:
        """Extract SendCode URL from the HTML response"""
        # Look for the SendCode form action
        # Pattern from HAR: /{policy}/SelfAsserted/DisplayControlAction/vbeta/VerificationControlSignUpPhone/SendCode
        form_match = re.search(r'<form[^>]*action=["\']([^"\']+SendCode[^"\']*)["\']', html)
        if form_match:
            send_code_url = form_match.group(1)
            ColorPrint.debug(f"Found SendCode form action: {send_code_url}")
            return send_code_url
        
        # Try alternative pattern - look for the endpoint in the HTML
        endpoint_match = re.search(r'/SelfAsserted/DisplayControlAction/vbeta/[^"\']+/SendCode', html)
        if endpoint_match:
            send_code_url = endpoint_match.group(0)
            ColorPrint.debug(f"Found SendCode endpoint: {send_code_url}")
            return send_code_url
        
        return None
    
    def send_otp_code(self, phone: str, csrf_token: str, tx: str, page_html: str) -> Dict:
        """Step 5: Send OTP code - extract URL from the confirmed page"""
        ColorPrint.step("Sending OTP code...")
        
        # Fix tx if placeholder
        if tx == '+t.transId+' or tx == '+t.transId+':
            real_tx = self._get_tx_from_cookie()
            if real_tx:
                tx = real_tx
                ColorPrint.debug(f"Using recovered tx for send: {tx[:50]}...")
        
        # Try to extract SendCode URL from the HTML
        send_code_url = self._extract_send_code_url(page_html)
        
        # If not found, construct from the HAR pattern
        if not send_code_url:
            send_code_url = f"/{B2C_POLICY}/SelfAsserted/DisplayControlAction/vbeta/VerificationControlSignUpPhone/SendCode"
            ColorPrint.debug(f"Using constructed SendCode URL: {send_code_url}")
        
        # Ensure the URL is absolute
        if send_code_url.startswith('/'):
            send_url = f"{self.base_url}{send_code_url}"
        elif send_code_url.startswith('http'):
            send_url = send_code_url
        else:
            send_url = f"{self.base_url}/{send_code_url}"
        
        # Make sure the URL ends with SendCode
        if not send_url.endswith('SendCode'):
            if send_url.endswith('/'):
                send_url += 'SendCode'
            else:
                send_url += '/SendCode'
        
        params = {
            'tx': tx,
            'p': B2C_POLICY
        }
        
        data = {
            'strongAuthenticationPhoneNumber': phone
        }
        
        headers = {
            'x-csrf-token': csrf_token,
            'Content-Type': 'application/x-www-form-urlencoded',
            'Origin': 'https://my2.tod.tv',
            'Referer': f"{self.base_url}/{B2C_POLICY}/api/SelfAsserted/confirmed",
            'Accept': 'application/json, text/plain, */*',
            'X-Requested-With': 'XMLHttpRequest'
        }
        
        if self.debug:
            ColorPrint.debug(f"Send OTP URL: {send_url}")
            ColorPrint.debug(f"Phone: {phone}")
            ColorPrint.debug(f"Data: {data}")
            ColorPrint.debug(f"CSRF: {csrf_token[:30]}...")
            ColorPrint.debug(f"TX: {tx[:50]}...")
        
        try:
            response = self.session.post(send_url, params=params, data=data, headers=headers, timeout=30)
            
            if self.debug:
                ColorPrint.debug(f"Status: {response.status_code}")
                ColorPrint.debug(f"Response: {response.text[:200]}")
            
            if response.status_code != 200:
                raise Exception(f"Failed to send OTP: HTTP {response.status_code} - {response.text}")
            
            # Handle concatenated JSON response
            response_text = response.text.strip()
            results = []
            brace_count = 0
            start_pos = 0
            
            for i, char in enumerate(response_text):
                if char == '{':
                    if brace_count == 0:
                        start_pos = i
                    brace_count += 1
                elif char == '}':
                    brace_count -= 1
                    if brace_count == 0:
                        json_str = response_text[start_pos:i+1]
                        try:
                            obj = json.loads(json_str)
                            results.append(obj)
                        except:
                            pass
            
            if not results:
                raise Exception(f"No valid JSON found: {response_text[:200]}")
            
            # Look for success
            success_result = None
            for result in results:
                if result.get('status') == '200':
                    success_result = result
                    break
            
            if success_result:
                ColorPrint.success("OTP sent successfully!")
                ColorPrint.info(f"Check your phone {phone} for the code")
                if 'message' in success_result:
                    ColorPrint.info(f"Message: {success_result['message']}")
                return success_result
            else:
                # Check if we got a 400 with a message
                first_result = results[0] if results else {}
                if first_result.get('status') == '400':
                    error_msg = first_result.get('message', '')
                    if 'already' in error_msg.lower() or 'exists' in error_msg.lower():
                        ColorPrint.info("Phone already has an OTP sent recently")
                        return {'status': '200', 'message': 'OTP may already be sent'}
                raise Exception(f"OTP send failed: {first_result}")
                
        except json.JSONDecodeError:
            self._save_html(response.text, "send_otp_html")
            raise Exception(f"Unexpected response format: {response.text[:200]}")
        except requests.exceptions.RequestException as e:
            ColorPrint.error(f"Request failed: {e}")
            raise
    
    def send_otp(self, phone: str, name: str = "User") -> Dict:
        """Complete flow to send OTP"""
        ColorPrint.header("📱 Starting OTP Send Process")
        ColorPrint.info(f"Phone: {phone}")
        ColorPrint.info(f"Name: {name}")
        print()
        
        try:
            # Step 0: Load TOD page first
            ColorPrint.step("Loading TOD onboarding page...")
            tod_url = f"{self.tod_base}/en/new-onboarding-v2"
            response = self.session.get(tod_url, timeout=30)
            if response.status_code == 200:
                ColorPrint.success("TOD page loaded")
                self._save_html(response.text, "tod_page")
            else:
                ColorPrint.info(f"TOD page returned {response.status_code}, continuing anyway...")
            
            # Step 1: Initialize session
            session_data = self.initialize_session(phone)
            csrf_token = session_data['csrf_token']
            tx = session_data['tx']
            
            if not csrf_token:
                raise Exception("Failed to get CSRF token")
            if not tx:
                raise Exception("Failed to get tx token")
            
            # Step 2: Solve captcha
            captcha_token = self.solve_captcha()
            
            # Step 3: Submit form
            submit_result = self.submit_signup_form(
                phone, name, captcha_token, csrf_token, tx
            )
            
            # Step 4: Confirm - this is CRITICAL and must use the correct URL
            new_csrf, confirm_html = self.confirm_self_asserted(csrf_token, tx, phone)
            
            # Step 5: Send OTP
            otp_result = self.send_otp_code(phone, new_csrf, tx, confirm_html)
            
            ColorPrint.header("✅ OTP Send Complete!")
            ColorPrint.success(f"OTP sent to {phone}")
            ColorPrint.info("You can now enter the verification code to complete login")
            
            return {
                'success': True,
                'phone': phone,
                'csrf_token': new_csrf,
                'tx': tx,
                'otp_result': otp_result,
                'captcha_tokens_used': self.captcha_tokens_used
            }
            
        except Exception as e:
            ColorPrint.header("❌ OTP Send Failed")
            ColorPrint.error(str(e))
            
            if self.debug:
                ColorPrint.debug(f"Exception type: {type(e).__name__}")
                import traceback
                traceback.print_exc()
            
            return {
                'success': False,
                'error': str(e),
                'captcha_tokens_used': self.captcha_tokens_used
            }

def main():
    """Main entry point"""
    print(f"{Fore.CYAN}{Style.BRIGHT}")
    print("╔══════════════════════════════════════════════════╗")
    print("║        TOD OTP Sender - Termux v1.1             ║")
    print("║        Built with CapSolver + Proxy Support     ║")
    print("╚══════════════════════════════════════════════════╝")
    print(Style.RESET_ALL)
    
    # Get input
    phone = input(f"{Fore.YELLOW}Enter phone number (e.g., +218913130057): {Style.RESET_ALL}").strip()
    if not phone:
        print(f"{Fore.RED}Phone number required!{Style.RESET_ALL}")
        return
    
    # Add + if missing
    if not phone.startswith('+'):
        phone = '+' + phone
    
    name = input(f"{Fore.YELLOW}Enter display name (optional, default: User): {Style.RESET_ALL}").strip()
    if not name:
        name = "User"
    
    # Create sender
    sender = TODOTPSender(debug=True)
    
    # Send OTP
    result = sender.send_otp(phone, name)
    
    if result['success']:
        print(f"\n{Fore.GREEN}✓ OTP sent successfully!{Style.RESET_ALL}")
        if result.get('captcha_tokens_used'):
            print(f"{Fore.CYAN}Used {len(result['captcha_tokens_used'])} captcha token(s){Style.RESET_ALL}")
    else:
        print(f"\n{Fore.RED}✗ Failed to send OTP{Style.RESET_ALL}")
        print(f"{Fore.RED}Error: {result.get('error', 'Unknown error')}{Style.RESET_ALL}")
    
    print(f"\n{Fore.YELLOW}Check ~/tod_debug.log for detailed logs{Style.RESET_ALL}")

if __name__ == "__main__":
    main()
