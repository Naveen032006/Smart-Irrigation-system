# ============================================
# Smart Irrigation System - Main Control Script
# ============================================

import serial
import time
import joblib
import requests
import pandas as pd
from datetime import datetime

# ======== CONFIGURATION ========
MODEL_PATH = "model/irrigation_model.pkl"
ENCODER_PATH = "model/label_encoders.pkl"
ESP_PORT = "COM13"  # ⚠️ Change this to your ESP32 COM port
BAUD_RATE = 115200
API_KEY = "c6c6894b0fd0434e8d1101815252710"  # ⚠️ Replace with your key
CITY = "Chennai"
INTERVAL = 5 # test fast, later set 300

# ======== LOAD MODEL & ENCODERS ========
print("🔄 Loading model and encoders...")
model = joblib.load(MODEL_PATH)
label_encoders = joblib.load(ENCODER_PATH)
print("✅ Model and encoders loaded successfully.\n")

# ======== CONNECT TO ESP32 ========
print("🔌 Connecting to ESP32...")
esp = serial.Serial(ESP_PORT, BAUD_RATE, timeout=2)
time.sleep(2)
print("✅ ESP32 connected!\n")

# ======== USER INPUTS ========
crop_name = input("Enter Crop Name: ")
crop_type = input("Enter Crop Type: ")
soil_type = input("Enter Soil Type: ")

# Encode manual inputs using saved label encoders
def encode_input(col, value):
    le = label_encoders.get(col)
    if le:
        try:
            return le.transform([value])[0]
        except ValueError:
            print(f"⚠️ '{value}' not seen in training for {col}. Using first class instead.")
            return le.transform([le.classes_[0]])[0]
    return value

crop_encoded = encode_input("Crop", crop_name)
crop_type_encoded = encode_input("CropType", crop_type)
soil_type_encoded = encode_input("SoilType", soil_type)

# ======== GET WEATHER DATA ========
def get_weather():
    try:
        url = f"http://api.weatherapi.com/v1/current.json?key={API_KEY}&q={CITY}&aqi=no"
        response = requests.get(url).json()
        temp = response["current"]["temp_c"]
        humidity = response["current"]["humidity"]
        rainfall_rate = response["current"].get("precip_mm", 0)
        rainfall_prob = rainfall_rate  # Simplified assumption
        return temp, humidity, rainfall_rate, rainfall_prob
    except Exception as e:
        print("⚠️ Weather API Error:", e)
        return None, None, None, None

# ======== GET SOIL MOISTURE FROM ESP32 ========
def get_soil_moisture():
    try:
        esp.flushInput()
        line = esp.readline().decode().strip()
        if line:
            return float(line)
    except Exception as e:
        print("⚠️ ESP32 Read Error:", e)
    return None

# ======== SEND PUMP COMMAND TO ESP32 ========
def send_pump_command(status):
    try:
       
        esp.write((status + "\n").encode())
    except Exception as e:
        print("⚠️ Send Command Error:", e)

# ======== MAIN LOOP ========
print("\n🌾 Smart Irrigation System Running...\n")

while True:
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    soil_moisture = get_soil_moisture()
    temperature, humidity, rainfall_rate, rainfall_prob = get_weather()

    if soil_moisture is None or temperature is None:
        print("⚠️ Missing data — skipping cycle.")
        time.sleep(5)
        continue

    # ✅ Corrected column names to match training
    input_data = pd.DataFrame([{
        "Crop": crop_encoded,
        "CropType": crop_type_encoded,
        "SoilType": soil_type_encoded,
        "SoilMoisture": soil_moisture,
        "Temperature": temperature,
        "Humidity": humidity,
        "RainfallRate": rainfall_rate,
        "RainfallProbability": rainfall_prob
    }])

    # Predict pump status
    try:
        prediction = model.predict(input_data)[0]
        status = "ON" if prediction == 1 else "OFF"
    except Exception as e:
        print("⚠️ Prediction Error:", e)
        status = "OFF"

    # Send command to ESP32
    send_pump_command(status)

    # Log output
    print(f"[{timestamp}] 🌡️ Temp: {temperature}°C | 💧 Soil: {soil_moisture:.2f}% | "
          f"Humidity: {humidity}% | Rain: {rainfall_prob}mm → 🪣 Pump: {status}")

    time.sleep(INTERVAL)
