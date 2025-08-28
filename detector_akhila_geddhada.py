import csv
import json
import re
import sys

class PIIDetector:
    def __init__(self):
        self.phone_pattern = re.compile(r'^\d{10}$')
        self.aadhar_pattern = re.compile(r'^\d{12}$|^\d{4}\s\d{4}\s\d{4}$')
        self.passport_pattern = re.compile(r'^[A-Z]\d{7}$|^[A-Z]{1,2}\d{6,7}$')
        self.upi_pattern = re.compile(r'^\d{10}@[a-zA-Z0-9.-]+$|^[a-zA-Z0-9._-]+@(upi|paytm|phonepe|ybl|gpay|amazonpay|freecharge|mobikwik|olamoney|jiopay)$', re.IGNORECASE)
        self.name_pattern = re.compile(r'^[A-Z][a-z]+ [A-Z][a-z]+(?:\s[A-Z][a-z]+)*$')
        self.email_pattern = re.compile(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$')
        self.address_pattern = re.compile(r'^\d+\s+[A-Za-z\s,.-]+,\s*[A-Za-z\s]+,\s*\d{6}$')
        self.ip_pattern = re.compile(r'^(?:(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\.){3}(?:25[0-5]|2[0-4]\d|[01]?\d\d?)$')
        
        self.non_pii_patterns = [
            re.compile(r'^(TXN|ORD|PROD|CUST|DEV|SESS|API|BATCH|BUILD|CAM)\w+$', re.IGNORECASE),
            re.compile(r'^[A-Z][a-z]+$'),
            re.compile(r'^\d{6}$'),
            re.compile(r'@(flipkart|system|admin|support|newsletter)\.', re.IGNORECASE)
        ]

    def is_standalone_pii(self, key, value):
        if not isinstance(value, str):
            value = str(value)
        value = value.strip()
        
        for pattern in self.non_pii_patterns:
            if pattern.search(value):
                return False
        
        if key == 'phone' or self.phone_pattern.match(value):
            return True
        if key == 'aadhar' or self.aadhar_pattern.match(value):
            return True
        if key == 'passport' or self.passport_pattern.match(value):
            return True
        if key == 'upi_id' or self.upi_pattern.match(value):
            return True
        
        return False

    def get_combinatorial_fields(self, data):
        fields = set()
        for key, value in data.items():
            if not isinstance(value, str):
                continue
            value = value.strip()
            
            skip = False
            for pattern in self.non_pii_patterns:
                if pattern.search(value):
                    skip = True
                    break
            if skip:
                continue
            
            if (key == 'name' or key.endswith('name')) and self.name_pattern.match(value):
                fields.add(key)
            elif key == 'email' and self.email_pattern.match(value):
                fields.add(key)
            elif key == 'address' and self.address_pattern.match(value):
                fields.add(key)
            elif key == 'ip_address' and self.ip_pattern.match(value):
                fields.add(key)
            elif key == 'device_id' and len(value) > 3:
                fields.add(key)
        
        return fields

    def redact_value(self, key, value):
        if not isinstance(value, str):
            value = str(value)
        value = value.strip()
        
        if key == 'phone' or self.phone_pattern.match(value):
            if len(value) >= 10:
                return value[:2] + 'X' * (len(value) - 4) + value[-2:]
            return 'X' * len(value)
        
        elif key == 'aadhar' or self.aadhar_pattern.match(value):
            clean_value = re.sub(r'\s', '', value)
            if len(clean_value) >= 12:
                return clean_value[:2] + 'X' * 8 + clean_value[-2:]
            return 'X' * len(clean_value)
        
        elif key == 'passport' or self.passport_pattern.match(value):
            if len(value) >= 8:
                return value[0] + 'X' * (len(value) - 2) + value[-1]
            return 'X' * len(value)
        
        elif key == 'upi_id' or self.upi_pattern.match(value):
            parts = value.split('@')
            if len(parts) == 2:
                username = parts[0]
                domain = parts[1]
                if len(username) > 3:
                    masked_username = username[:2] + 'X' * (len(username) - 3) + username[-1]
                else:
                    masked_username = 'X' * len(username)
                return f"{masked_username}@{domain}"
            return 'X' * len(value)
        
        elif 'name' in key or self.name_pattern.match(value):
            parts = value.split()
            masked_parts = []
            for part in parts:
                if len(part) > 1:
                    masked_parts.append(part[0] + 'X' * (len(part) - 1))
                else:
                    masked_parts.append('X')
            return ' '.join(masked_parts)
        
        elif key == 'email' or self.email_pattern.match(value):
            parts = value.split('@')
            if len(parts) == 2:
                username = parts[0]
                domain = parts[1]
                if len(username) > 3:
                    masked_username = username[:2] + 'X' * (len(username) - 3) + username[-1]
                else:
                    masked_username = 'X' * len(username)
                return f"{masked_username}@{domain}"
            return 'X' * len(value)
        
        elif key == 'address':
            parts = value.split(',')
            if len(parts) >= 3:
                street = 'X' * 3 + parts[0][3:] if len(parts[0]) > 3 else 'X' * len(parts[0])
                city = 'X' * len(parts[1].strip())
                pincode = parts[2].strip()
                return f"{street}, {city}, {pincode}"
            return '[REDACTED_ADDRESS]'
        
        elif key == 'ip_address':
            parts = value.split('.')
            if len(parts) == 4:
                return 'XXX.XXX.' + '.'.join(parts[2:])
            return 'XXX.XXX.XXX.XXX'
        
        else:
            return '[REDACTED_PII]'

    def analyze_record(self, data):
        pii_fields = set()
        redacted_data = data.copy()
        
        for key, value in data.items():
            if isinstance(value, str) and value.strip():
                if self.is_standalone_pii(key, value):
                    pii_fields.add(key)
                    redacted_data[key] = self.redact_value(key, value)
        
        combo_fields = self.get_combinatorial_fields(data)
        if len(combo_fields) >= 2:
            pii_fields.update(combo_fields)
            for field in combo_fields:
                if field in data and isinstance(data[field], str):
                    redacted_data[field] = self.redact_value(field, data[field])
        
        is_pii = len(pii_fields) > 0
        return is_pii, redacted_data

def main():
    if len(sys.argv) != 2:
        print("Usage: python3 detector_akhila_geddhada.py <input_csv_file>")
        sys.exit(1)
    
    input_file = sys.argv[1]
    output_file = "redacted_output_akhila_geddhada.csv"
    
    detector = PIIDetector()
    
    try:
        with open(input_file, 'r', encoding='utf-8') as infile, \
             open(output_file, 'w', encoding='utf-8', newline='') as outfile:
            
            reader = csv.DictReader(infile)
            writer = csv.DictWriter(outfile, fieldnames=['record_id', 'redacted_data_json', 'is_pii'])
            writer.writeheader()
            
            for row in reader:
                try:
                    record_id = row['record_id']
                    data_json = row['data_json']
                    data = json.loads(data_json)
                    
                    is_pii, redacted_data = detector.analyze_record(data)
                    
                    writer.writerow({
                        'record_id': record_id,
                        'redacted_data_json': json.dumps(redacted_data, ensure_ascii=False),
                        'is_pii': str(is_pii)
                    })
                    
                except (json.JSONDecodeError, KeyError):
                    continue
    
    except FileNotFoundError:
        print(f"Error: File {input_file} not found")
        sys.exit(1)

if __name__ == "__main__":
    main()