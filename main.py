#!/usr/bin/env python3
"""
TOD OTP Sender - Termux Version (Streamlined)
Optimized for Android Termux environment with batch processing
"""

import requests
import json
import time
import uuid
import base64
import re
import logging
from urllib.parse import urlparse, parse_qs
from typing import Dict, Optional, Tuple
from datetime import datetime
import os
import sys
import random

# Disable all logging by default
logging.disable(logging.CRITICAL)

# Import config
from config import *

# Simple color support
try:
    from colorama import init, Fore, Style
    init(autoreset=True)
except ImportError:
    class Fore:
        GREEN = '\033[92m'
        RED = '\033[91m'
        YELLOW = '\033[93m'
        CYAN = '\033[96m'
        RESET = '\033[0m'
    
    class Style:
        BRIGHT = ''
        RESET_ALL = '\033[0m'

# Debug logger
class DebugLogger:
    """Simple debug logger that respects DEBUG flag"""
    @staticmethod
    def log(msg):
        if DEBUG:
            print(f"{Fore.MAGENTA}[DEBUG] {msg}{Fore.RESET}")
    
    @staticmethod
    def request(url, method="GET", data=None):
        if DEBUG:
            print(f"{Fore.MAGENTA}[DEBUG] {method} {url}{Fore.RESET}")
            if data:
                print(f"{Fore.MAGENTA}[DEBUG] Data: {data}{Fore.RESET}")
    
    @staticmethod
    def response(status, text=""):
        if DEBUG:
            print(f"{Fore.MAGENTA}[DEBUG] Status: {status}{Fore.RESET}")
            if text and len(text) < 500:
                print(f"{Fore.MAGENTA}[DEBUG] Response: {text[:200]}{Fore.RESET}")

# Random name generator
FIRST_NAMES = [
    "Ahmed", "Mohammed", "Ali", "Hassan", "Hussein", "Omar", "Osman", "Yusuf",
    "Ibrahim", "Ismail", "Adam", "Nasser", "Khalid", "Saeed", "Rashid", "Mansour",
    "Jamal", "Kamal", "Faisal", "Sultan", "Noor", "Amir", "Zayn", "Rayan",
    "Salem", "Tariq", "Zayed", "Hamza", "Bilal", "Saif", "Malik", "Shahid"
]

LAST_NAMES = [
    "Al-Rashid", "Al-Fahd", "Al-Saud", "Al-Mansour", "Al-Otaibi", "Al-Ghamdi",
    "Al-Dosari", "Al-Shammari", "Al-Harbi", "Al-Mutairi", "Al-Enezi", "Al-Rajhi",
    "Al-Subaie", "Al-Qahtani", "Al-Zahrani", "Al-Ghamdi", "Al-Omari", "Al-Shehri"
]

def generate_random_name():
    """Generate a random Arabic-style name"""
    first = random.choice(FIRST_NAMES)
    last = random.choice(LAST_NAMES)
    return f"{first} {last}"

class TODOTPSender:
    def __init__(self):
        self.session = self._create_session()
        self.base_url = f"https://my2.tod.tv/{B2C_TENANT}"
        self.tod_base = "https://www.tod.tv"
        self.tx = None
        self.csrf_token = None
        
        if DEBUG:
            DebugLogger.log(f"TOD OTP Sender initialized")
            DebugLogger.log(f"Proxy: {PROXY.split('@')[1] if '@' in PROXY else PROXY}")
            DebugLogger.log(f"User-Agent: {ANDROID_USER_AGENT[:50]}...")
    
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
            if DEBUG:
                DebugLogger.log(f"Proxy configured: {host}")
        
        # Setup headers
        session.headers.update({
            'User-Agent': ANDROID_USER_AGENT,
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
            'Accept-Encoding': 'gzip, deflate, br',
            'DNT': '1',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
        })
        
        return session
    
    def _get_csrf_from_cookie(self) -> Optional[str]:
        """Get CSRF token from cookie"""
        cookies = self.session.cookies.get_dict()
        csrf = cookies.get('x-ms-cpim-csrf')
        if DEBUG and csrf:
            DebugLogger.log(f"CSRF from cookie: {csrf[:30]}...")
        return csrf
    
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
                        tx_value = f"StateProperties={base64.b64encode(json.dumps({'TID': tid}).encode()).decode()}"
                        if DEBUG:
                            DebugLogger.log(f"TX from cookie: {tx_value[:50]}...")
                        return tx_value
            except:
                pass
        return None
    
    def _parse_b2c_page(self, html: str, url: str) -> Dict:
        """Parse B2C page to extract CSRF and tx"""
        result = {'csrf_token': None, 'tx': None}
        
        # Get CSRF from cookie
        csrf_cookie = self._get_csrf_from_cookie()
        if csrf_cookie:
            result['csrf_token'] = csrf_cookie
        
        # Try to get tx from URL
        parsed = urlparse(url)
        query_params = parse_qs(parsed.query)
        tx_param = query_params.get('tx', [None])[0]
        if tx_param:
            result['tx'] = tx_param
            if DEBUG:
                DebugLogger.log(f"TX from URL: {tx_param[:50]}...")
        
        # Try to get csrf from URL
        if not result['csrf_token']:
            csrf_param = query_params.get('csrf_token', [None])[0]
            if csrf_param:
                result['csrf_token'] = csrf_param
                if DEBUG:
                    DebugLogger.log(f"CSRF from URL: {csrf_param[:30]}...")
        
        # Try HTML for csrf
        if not result['csrf_token']:
            csrf_meta = re.search(r'<meta\s+name=["\']csrf["\']\s+content=["\']([^"\']+)["\']', html, re.I)
            if csrf_meta:
                result['csrf_token'] = csrf_meta.group(1)
                if DEBUG:
                    DebugLogger.log("CSRF from meta tag")
        
        if not result['csrf_token']:
            csrf_input = re.search(r'<input\s+type=["\']hidden["\']\s+name=["\']csrf_token["\']\s+value=["\']([^"\']+)["\']', html, re.I)
            if csrf_input:
                result['csrf_token'] = csrf_input.group(1)
                if DEBUG:
                    DebugLogger.log("CSRF from hidden input")
        
        # Try HTML for tx
        if not result['tx']:
            tx_script = re.search(r'tx\s*=\s*["\']([^"\']+)["\']', html)
            if tx_script:
                result['tx'] = tx_script.group(1)
                if DEBUG:
                    DebugLogger.log("TX from script tag")
        
        if not result['tx']:
            tx_from_cookie = self._get_tx_from_cookie()
            if tx_from_cookie:
                result['tx'] = tx_from_cookie
        
        return result
    
    def load_tod_page(self):
        """Load the initial TOD page"""
        url = f"{self.tod_base}/en/new-onboarding-v2"
        if DEBUG:
            DebugLogger.request(url, "GET")
        try:
            response = self.session.get(url, timeout=30)
            if DEBUG:
                DebugLogger.response(response.status_code)
        except:
            if DEBUG:
                DebugLogger.log("Failed to load TOD page")
            pass
    
    def initialize_session(self, phone: str) -> Dict:
        """Initialize B2C session"""
        if DEBUG:
            DebugLogger.log(f"Initializing session for: {phone}")
        
        self.load_tod_page()
        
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
        
        if DEBUG:
            DebugLogger.request(url, "GET", params)
        
        try:
            response = self.session.get(url, params=params, allow_redirects=True, timeout=30)
            
            if DEBUG:
                DebugLogger.response(response.status_code, response.text[:200])
            
            if response.status_code != 200:
                raise Exception(f"HTTP {response.status_code}")
            
            page_data = self._parse_b2c_page(response.text, response.url)
            
            if page_data['csrf_token']:
                self.csrf_token = page_data['csrf_token']
                self.tx = page_data['tx']
                if DEBUG:
                    DebugLogger.log(f"Session initialized. CSRF: {self.csrf_token[:30]}..., TX: {self.tx[:30] if self.tx else 'None'}...")
                return page_data
            else:
                raise Exception("Failed to get CSRF token")
                
        except Exception as e:
            if DEBUG:
                DebugLogger.log(f"Session init failed: {str(e)}")
            raise Exception(f"Session init failed: {str(e)}")
    
    def solve_captcha(self) -> str:
        """Solve reCAPTCHA via CapSolver"""
        if DEBUG:
            DebugLogger.log("Solving captcha via CapSolver")
        
        sys.stdout.write(f"{Fore.CYAN}⏳ Solving captcha...{Fore.RESET}")
        sys.stdout.flush()
        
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
        
        if DEBUG:
            DebugLogger.log(f"CapSolver task data: {json.dumps(task_data, indent=2)[:500]}")
        
        try:
            create_response = requests.post(
                "https://api.capsolver.com/createTask",
                json=task_data,
                timeout=30
            )
            
            if DEBUG:
                DebugLogger.response(create_response.status_code, create_response.text[:200])
            
            if create_response.status_code != 200:
                raise Exception("API error")
            
            task_result = create_response.json()
            if task_result.get('errorId') != 0:
                raise Exception(task_result.get('errorDescription', 'Unknown error'))
            
            task_id = task_result.get('taskId')
            if DEBUG:
                DebugLogger.log(f"CapSolver Task ID: {task_id}")
            
            # Wait for solution
            spinner = ['⠋', '⠙', '⠹', '⠸', '⠼', '⠴', '⠦', '⠧', '⠇', '⠏']
            max_attempts = 30
            
            for attempt in range(max_attempts):
                time.sleep(2)
                spin_idx = attempt % len(spinner)
                sys.stdout.write(f"\r{Fore.CYAN}⏳ {spinner[spin_idx]} Solving captcha... {attempt * 2}s{Fore.RESET}")
                sys.stdout.flush()
                
                result_response = requests.post(
                    "https://api.capsolver.com/getTaskResult",
                    json={
                        "clientKey": CAPSOLVER_API_KEY,
                        "taskId": task_id
                    },
                    timeout=30
                )
                
                if result_response.status_code != 200:
                    continue
                
                result = result_response.json()
                
                if result.get('status') == 'ready':
                    token = result.get('solution', {}).get('gRecaptchaResponse')
                    if token:
                        sys.stdout.write(f"\r{Fore.GREEN}✓ Captcha solved successfully!{Fore.RESET}\n")
                        sys.stdout.flush()
                        if DEBUG:
                            DebugLogger.log(f"Captcha token: {token[:50]}...")
                        return token
                    else:
                        raise Exception("No token found")
                
                elif result.get('status') == 'failed':
                    raise Exception(result.get('errorDescription', 'Failed'))
            
            raise Exception("Timeout")
            
        except Exception as e:
            sys.stdout.write(f"\r{Fore.RED}✗ Captcha failed: {str(e)}{Fore.RESET}\n")
            sys.stdout.flush()
            if DEBUG:
                DebugLogger.log(f"Captcha error: {str(e)}")
            raise
    
    def submit_signup_form(self, phone: str, name: str, captcha_token: str, 
                          csrf_token: str, tx: str) -> Dict:
        """Submit the signup form"""
        if DEBUG:
            DebugLogger.log(f"Submitting signup form for {phone} with name {name}")
        
        # Fix tx if placeholder
        if tx == '+t.transId+' or tx == '+t.transId+':
            real_tx = self._get_tx_from_cookie()
            if real_tx:
                tx = real_tx
                if DEBUG:
                    DebugLogger.log(f"Fixed TX from placeholder: {tx[:50]}...")
        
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
        
        if DEBUG:
            DebugLogger.request(url, "POST", data)
            DebugLogger.log(f"CSRF: {csrf_token[:30]}...")
        
        try:
            response = self.session.post(url, params=params, data=data, headers=headers, timeout=30)
            
            if DEBUG:
                DebugLogger.response(response.status_code, response.text[:200])
            
            if response.status_code != 200:
                raise Exception(f"HTTP {response.status_code}")
            
            response_text = response.text.strip()
            
            # Parse JSON response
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
                raise Exception("No JSON found")
            
            # Check for success or login flow
            for result in results:
                if result.get('status') == '200':
                    if DEBUG:
                        DebugLogger.log("Form submitted successfully")
                    return {'status': '200'}
            
            # Check if phone exists (login flow)
            first_result = results[0] if results else {}
            error_msg = json.dumps(first_result).lower()
            if 'already exists' in error_msg or 'already used' in error_msg:
                if DEBUG:
                    DebugLogger.log("Phone already registered, using login flow")
                return {'status': '200', 'is_login_flow': True}
            
            raise Exception("Submission failed")
                
        except Exception as e:
            if DEBUG:
                DebugLogger.log(f"Form submission error: {str(e)}")
            raise Exception(f"Form submission failed: {str(e)}")
    
    def confirm_self_asserted(self, csrf_token: str, tx: str) -> Tuple[str, str]:
        """Confirm the self-asserted step"""
        if DEBUG:
            DebugLogger.log("Confirming self-asserted step")
        
        # Fix tx if placeholder
        if tx == '+t.transId+' or tx == '+t.transId+':
            real_tx = self._get_tx_from_cookie()
            if real_tx:
                tx = real_tx
                if DEBUG:
                    DebugLogger.log(f"Fixed TX for confirm: {tx[:50]}...")
        
        url = f"{self.base_url}/{B2C_POLICY}/api/SelfAsserted/confirmed"
        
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
        
        if DEBUG:
            DebugLogger.request(url, "GET", params)
        
        try:
            response = self.session.get(url, params=params, headers=headers, allow_redirects=True, timeout=30)
            
            if DEBUG:
                DebugLogger.response(response.status_code, response.text[:200])
            
            if response.status_code != 200:
                raise Exception(f"HTTP {response.status_code}")
            
            if DEBUG:
                DebugLogger.log("Confirmation successful")
            
            return csrf_token, response.text
            
        except Exception as e:
            if DEBUG:
                DebugLogger.log(f"Confirmation error: {str(e)}")
            raise Exception(f"Confirmation failed: {str(e)}")
    
    def _extract_send_code_url(self, html: str) -> Optional[str]:
        """Extract SendCode URL from HTML"""
        form_match = re.search(r'<form[^>]*action=["\']([^"\']+SendCode[^"\']*)["\']', html)
        if form_match:
            url = form_match.group(1)
            if DEBUG:
                DebugLogger.log(f"Found SendCode URL in form: {url}")
            return url
        
        endpoint_match = re.search(r'/SelfAsserted/DisplayControlAction/vbeta/[^"\']+/SendCode', html)
        if endpoint_match:
            url = endpoint_match.group(0)
            if DEBUG:
                DebugLogger.log(f"Found SendCode endpoint: {url}")
            return url
        
        if DEBUG:
            DebugLogger.log("No SendCode URL found, using constructed URL")
        return None
    
    def send_otp_code(self, phone: str, csrf_token: str, tx: str, page_html: str) -> Dict:
        """Send OTP code"""
        if DEBUG:
            DebugLogger.log(f"Sending OTP to {phone}")
        
        # Fix tx if placeholder
        if tx == '+t.transId+' or tx == '+t.transId+':
            real_tx = self._get_tx_from_cookie()
            if real_tx:
                tx = real_tx
                if DEBUG:
                    DebugLogger.log(f"Fixed TX for OTP send: {tx[:50]}...")
        
        # Extract or construct SendCode URL
        send_code_url = self._extract_send_code_url(page_html)
        
        if not send_code_url:
            send_code_url = f"/{B2C_POLICY}/SelfAsserted/DisplayControlAction/vbeta/VerificationControlSignUpPhone/SendCode"
        
        if send_code_url.startswith('/'):
            send_url = f"{self.base_url}{send_code_url}"
        elif send_code_url.startswith('http'):
            send_url = send_code_url
        else:
            send_url = f"{self.base_url}/{send_code_url}"
        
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
        
        if DEBUG:
            DebugLogger.request(send_url, "POST", data)
            DebugLogger.log(f"CSRF: {csrf_token[:30]}...")
        
        try:
            response = self.session.post(send_url, params=params, data=data, headers=headers, timeout=30)
            
            if DEBUG:
                DebugLogger.response(response.status_code, response.text[:200])
            
            if response.status_code != 200:
                raise Exception(f"HTTP {response.status_code}")
            
            response_text = response.text.strip()
            
            # Parse JSON response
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
                raise Exception("No JSON found")
            
            # Check for success
            for result in results:
                if result.get('status') == '200':
                    if DEBUG:
                        DebugLogger.log(f"OTP sent successfully: {result}")
                    return result
            
            # Check if OTP already sent
            first_result = results[0] if results else {}
            if first_result.get('status') == '400':
                error_msg = first_result.get('message', '').lower()
                if 'already' in error_msg or 'exists' in error_msg:
                    if DEBUG:
                        DebugLogger.log("OTP already sent recently")
                    return {'status': '200', 'message': 'OTP already sent'}
            
            if DEBUG:
                DebugLogger.log(f"OTP send failed: {first_result}")
            raise Exception(f"OTP send failed: {first_result}")
                
        except Exception as e:
            if DEBUG:
                DebugLogger.log(f"OTP send error: {str(e)}")
            raise Exception(f"OTP send failed: {str(e)}")
    
    def send_otp(self, phone: str) -> Dict:
        """Complete flow to send OTP"""
        if DEBUG:
            DebugLogger.log(f"Starting OTP flow for: {phone}")
        
        try:
            # Generate random name
            name = generate_random_name()
            if DEBUG:
                DebugLogger.log(f"Generated name: {name}")
            
            # Initialize session
            session_data = self.initialize_session(phone)
            csrf_token = session_data['csrf_token']
            tx = session_data['tx']
            
            if not csrf_token or not tx:
                return {'success': False, 'error': 'Failed to get tokens'}
            
            # Solve captcha
            captcha_token = self.solve_captcha()
            
            # Submit form
            submit_result = self.submit_signup_form(phone, name, captcha_token, csrf_token, tx)
            
            # Confirm
            new_csrf, confirm_html = self.confirm_self_asserted(csrf_token, tx)
            
            # Send OTP
            otp_result = self.send_otp_code(phone, new_csrf, tx, confirm_html)
            
            if DEBUG:
                DebugLogger.log(f"OTP flow completed successfully for {phone}")
            
            return {
                'success': True,
                'phone': phone,
                'name': name,
                'otp_result': otp_result
            }
            
        except Exception as e:
            if DEBUG:
                DebugLogger.log(f"OTP flow failed: {str(e)}")
            return {
                'success': False,
                'phone': phone,
                'error': str(e)
            }

def load_numbers_from_file(filepath: str) -> list:
    """Load phone numbers from a text file - keeps numbers as-is"""
    numbers = []
    try:
        with open(filepath, 'r') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#'):
                    # Remove any extra spaces but keep the number as-is
                    line = line.replace(' ', '').replace('\t', '')
                    if line:
                        # Keep the number exactly as provided (no + added)
                        numbers.append(line)
    except FileNotFoundError:
        print(f"{Fore.RED}✗ File not found: {filepath}{Fore.RESET}")
        return []
    except Exception as e:
        print(f"{Fore.RED}✗ Error reading file: {e}{Fore.RESET}")
        return []
    
    return numbers

def main():
    """Main entry point with batch processing"""
    print(f"{Fore.CYAN}{Style.BRIGHT}")
    print("╔══════════════════════════════════════════════════╗")
    print("║        TOD OTP Sender - Batch Mode              ║")
    print("║        Termux Edition                           ║")
    print("╚══════════════════════════════════════════════════╝")
    print(Style.RESET_ALL)
    
    if DEBUG:
        print(f"{Fore.YELLOW}⚠️ Debug mode is ENABLED - showing detailed logs{Fore.RESET}")
    else:
        print(f"{Fore.GREEN}✓ Debug mode is DISABLED - showing minimal output{Fore.RESET}")
    
    print()
    
    # Get file path
    filepath = input(f"{Fore.YELLOW}Enter path to numbers.txt: {Fore.RESET}").strip()
    
    if not filepath:
        print(f"{Fore.RED}✗ File path required!{Fore.RESET}")
        return
    
    # Expand ~ to home directory
    if filepath.startswith('~'):
        filepath = os.path.expanduser(filepath)
    
    # Load numbers
    numbers = load_numbers_from_file(filepath)
    
    if not numbers:
        print(f"{Fore.RED}✗ No valid numbers found in file{Fore.RESET}")
        return
    
    print(f"{Fore.GREEN}✓ Loaded {len(numbers)} numbers from {filepath}{Fore.RESET}")
    print(f"{Fore.YELLOW}Starting batch processing...{Fore.RESET}\n")
    
    # Process numbers
    sender = TODOTPSender()
    results = []
    
    for i, phone in enumerate(numbers, 1):
        print(f"\n{Fore.CYAN}[{i}/{len(numbers)}] Processing: {phone}{Fore.RESET}")
        print("-" * 40)
        
        result = sender.send_otp(phone)
        
        if result['success']:
            print(f"{Fore.GREEN}✓ OTP sent to {phone} (Name: {result.get('name', 'Unknown')}){Fore.RESET}")
            results.append({'phone': phone, 'status': 'SUCCESS', 'name': result.get('name')})
        else:
            print(f"{Fore.RED}✗ Failed to send OTP to {phone}: {result.get('error', 'Unknown error')}{Fore.RESET}")
            results.append({'phone': phone, 'status': 'FAILED', 'error': result.get('error')})
        
        # Add delay between attempts
        if i < len(numbers):
            time.sleep(3)
    
    # Show summary
    print(f"\n{Fore.CYAN}{'='*60}{Fore.RESET}")
    print(f"{Fore.CYAN}{Style.BRIGHT}📊 Summary{Fore.RESET}")
    print(f"{Fore.CYAN}{'='*60}{Fore.RESET}")
    
    successful = sum(1 for r in results if r['status'] == 'SUCCESS')
    failed = sum(1 for r in results if r['status'] == 'FAILED')
    
    print(f"{Fore.GREEN}✓ Successful: {successful}{Fore.RESET}")
    print(f"{Fore.RED}✗ Failed: {failed}{Fore.RESET}")
    print(f"{Fore.YELLOW}Total: {len(results)}{Fore.RESET}")
    
    # Save results to file
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    result_file = f"otp_results_{timestamp}.txt"
    
    try:
        with open(result_file, 'w') as f:
            f.write("TOD OTP Results\n")
            f.write("=" * 50 + "\n\n")
            for r in results:
                if r['status'] == 'SUCCESS':
                    f.write(f"✓ {r['phone']} - SUCCESS (Name: {r.get('name', 'Unknown')})\n")
                else:
                    f.write(f"✗ {r['phone']} - FAILED: {r.get('error', 'Unknown')}\n")
        
        print(f"\n{Fore.YELLOW}📝 Results saved to: {result_file}{Fore.RESET}")
    except:
        pass

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print(f"\n{Fore.YELLOW}⚠️ Interrupted by user{Fore.RESET}")
        sys.exit(0)
    except Exception as e:
        print(f"\n{Fore.RED}✗ Unexpected error: {e}{Fore.RESET}")
        sys.exit(1)
