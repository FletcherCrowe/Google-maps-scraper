from playwright.sync_api import sync_playwright
import pyautogui
import csv
import os
import time
import cv2
import numpy as np
import pytesseract
from PIL import Image
pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'
import re
import json

def find_crop_text_in_main(crop_image_path, main_image_path, min_conf=30):
    def normalize(text):
        text = text.lower()
        text = re.sub(r'[^a-z0-9 ]+', '', text)
        text = re.sub(r'\s+', ' ', text).strip()
        return text

    def get_words_with_boxes(img):
        data = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT)
        words = []

        for i in range(len(data["text"])):
            raw_text = str(data["text"][i]).strip()
            if not raw_text:
                continue

            try:
                conf = float(data["conf"][i])
            except:
                conf = -1

            if conf < min_conf:
                continue

            text = normalize(raw_text)
            if not text:
                continue

            words.append({
                "text": text,
                "left": int(data["left"][i]),
                "top": int(data["top"][i]),
                "width": int(data["width"][i]),
                "height": int(data["height"][i]),
            })

        return words

    crop_img = Image.open(crop_image_path)
    main_img = Image.open(main_image_path)

    crop_words = get_words_with_boxes(crop_img)
    main_words = get_words_with_boxes(main_img)

    if not crop_words:
        return None

    crop_text_list = [w["text"] for w in crop_words]
    main_text_list = [w["text"] for w in main_words]

    crop_joined = " ".join(crop_text_list)

    # Try exact sequence match first
    for i in range(len(main_text_list) - len(crop_text_list) + 1):
        window = main_text_list[i:i + len(crop_text_list)]
        if window == crop_text_list:
            matched = main_words[i:i + len(crop_text_list)]
            left = min(w["left"] for w in matched)
            top = min(w["top"] for w in matched)
            right = max(w["left"] + w["width"] for w in matched)
            bottom = max(w["top"] + w["height"] for w in matched)

            return {
                "crop_text": crop_joined,
                "left": left,
                "top": top,
                "width": right - left,
                "height": bottom - top
            }

    # Fallback: partial substring match
    for i in range(len(main_text_list)):
        combined = ""
        matched = []

        for j in range(i, len(main_text_list)):
            if combined:
                combined += " "
            combined += main_text_list[j]
            matched.append(main_words[j])

            if crop_joined in combined:
                left = min(w["left"] for w in matched)
                top = min(w["top"] for w in matched)
                right = max(w["left"] + w["width"] for w in matched)
                bottom = max(w["top"] + w["height"] for w in matched)

                return {
                    "crop_text": crop_joined,
                    "left": left,
                    "top": top,
                    "width": right - left,
                    "height": bottom - top
                }

            if len(combined) > len(crop_joined) + 20:
                break

    return None
def find_listing_rows(img, min_pixels=20, min_height=35, merge_gap=25, pad=12):
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    # Make text and icons stand out
    _, thresh = cv2.threshold(gray, 245, 255, cv2.THRESH_BINARY_INV)

    # Count "ink" pixels per row
    row_sums = np.sum(thresh > 0, axis=1)

    # Step 1: find raw bands
    bands = []
    in_block = False
    start = 0

    for y, val in enumerate(row_sums):
        if val > min_pixels and not in_block:
            start = y
            in_block = True
        elif val <= min_pixels and in_block:
            if y - start >= min_height:
                bands.append((start, y))
            in_block = False

    if in_block:
        bands.append((start, len(row_sums) - 1))

    # Step 2: merge nearby bands
    merged = []
    for band in bands:
        if not merged:
            merged.append(list(band))
        else:
            prev = merged[-1]
            if band[0] - prev[1] <= merge_gap:
                prev[1] = band[1]
            else:
                merged.append(list(band))

    # Step 3: add padding so the whole card is captured
    padded = []
    h = img.shape[0]
    for top, bottom in merged:
        top = max(0, top - pad)
        bottom = min(h - 1, bottom + pad)
        padded.append((top, bottom))

    return padded

def scroll_list(x, y, amount=-500):
    pyautogui.moveTo(x, y, duration=0.1)
    pyautogui.scroll(amount)
def save_last_used_index(index, json_filename="last_used_index.json"):
    """
    Saves the last used row/index number to a JSON file.
    """
    data = {"last_used_index": index}

    with open(json_filename, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)


def load_last_used_index(json_filename="last_used_index.json"):
    """
    Loads the last used row/index number from a JSON file.
    Returns 0 if file does not exist.
    """
    if not os.path.exists(json_filename):
        return 0

    with open(json_filename, "r", encoding="utf-8") as f:
        data = json.load(f)

    return data.get("last_used_index", 0)


def save_business_without_website(name, state, csv_filename="businesses_without_websites.csv"):
    """
    Appends one business to the CSV file.
    Writes header only if the file does not already exist.
    """
    file_exists = os.path.exists(csv_filename)

    with open(csv_filename, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)

        if not file_exists:
            writer.writerow(["business_name", "state"])

        writer.writerow([name, state])


def load_businesses_without_website(csv_filename="businesses_without_websites.csv"):
    """
    Reads all saved businesses from the CSV file.
    Returns a list of dictionaries.
    """
    if not os.path.exists(csv_filename):
        return []

    businesses = []

    with open(csv_filename, "r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)

        for row in reader:
            businesses.append(row)

    return businesses
# example
def save_crops(img, rows, output_folder="crops"):
    os.makedirs(output_folder, exist_ok=True)
    crop_paths = []

    for i, (top, bottom) in enumerate(rows):
        crop = img[top:bottom, :]
        path = os.path.join(output_folder, f"crop_{i}.png")
        cv2.imwrite(path, crop)
        crop_paths.append(path)

    return crop_paths


def template_match_in_crop(crop, template, threshold=0.8):
    crop_gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    template_gray = cv2.cvtColor(template, cv2.COLOR_BGR2GRAY)

    if crop_gray.shape[0] < template_gray.shape[0] or crop_gray.shape[1] < template_gray.shape[1]:
        return False, 0.0, None

    result = cv2.matchTemplate(crop_gray, template_gray, cv2.TM_CCOEFF_NORMED)
    _, max_val, _, max_loc = cv2.minMaxLoc(result)

    found = max_val >= threshold
    return found, max_val, max_loc


def check_crops_for_template(img, rows, template_path, threshold=0.8, output_folder="crops_debug"):
    os.makedirs(output_folder, exist_ok=True)

    template = cv2.imread(template_path)
    if template is None:
        raise FileNotFoundError(f"Could not load template image: {template_path}")

    results = []

    for i, (top, bottom) in enumerate(rows):
        crop = img[top:bottom, :]
        found, score, loc = template_match_in_crop(crop, template, threshold=threshold)

        debug_crop = crop.copy()

        if found and loc is not None:
            th, tw = template.shape[:2]
            x, y = loc
            cv2.rectangle(debug_crop, (x, y), (x + tw, y + th), (0, 255, 0), 2)

        label = f"found={found} score={score:.3f}"

        out_path = os.path.join(output_folder, f"crop_{i}_debug.png")
        cv2.imwrite(out_path, debug_crop)

        results.append({
            "index": i,
            "top": top,
            "bottom": bottom,
            "found": found,
            "score": score,
            "debug_path": out_path
        })

    return results
def write(data,filename='counties.csv'):
    file_exists = os.path.isfile(filename)
    if file_exists:
        print('Files real')
    else:
        print('file doesnt exist')
    
    with open(filename, mode="a", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)

        # Optional: write header if file is new
        if not file_exists:
            writer.writerow(["countie", "state", "population", "dayFounded"])
        # Write rows
        writer.writerows(data)
import csv

def read_us_cities(filename='us_cities_states_counties.csv'):
    cities = []

    with open(filename, mode="r", encoding="utf-8") as file:
        reader = csv.DictReader(file, delimiter="|")

        for row in reader:
            # Skip Puerto Rico
            if row["State short"] == "PR" or row["State full"] == "Puerto Rico":
                continue

            cities.append(row)

    return cities
def ImageStuff():
    pyautogui.screenshot('img.png',region=[(1920-1808),(1080-913),468,534]) 
def EndImgStuff():
    pyautogui.screenshot('EndImg.png',region=[(1920-1808),(1080-800),468,700]) 

def screenshot_bgr(region=[(1920-1808),(1080-913),500,534]):
    img = pyautogui.screenshot('img2.png',region=region)
    return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
def click_bgr_color(target_bgr, tolerance=10, region=None, min_area=50):
    """
    target_bgr: tuple like (200, 230, 240)
    tolerance: allowed difference on each channel
    region: (x, y, w, h) or None
    min_area: ignore tiny noisy matches
    """
    img = screenshot_bgr()

    target = np.array(target_bgr, dtype=np.uint8)
    lower = np.clip(target - tolerance, 0, 255).astype(np.uint8)
    upper = np.clip(target + tolerance, 0, 255).astype(np.uint8)

    mask = cv2.inRange(img, lower, upper)

    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    contours = [c for c in contours if cv2.contourArea(c) >= min_area]
    if not contours:
        return False

    largest = max(contours, key=cv2.contourArea)
    x, y, w, h = cv2.boundingRect(largest)

    click_x = x + w // 2
    click_y = y + h // 2

    if region:
        rx, ry, _, _ = region
        click_x += rx
        click_y += ry
    print(click_x,click_y)
    pyautogui.click(click_x+(1920-1808), click_y+(1080-913))
    return True
def save_last_used_index(index, json_filename="last_used_index.json"):
    with open(json_filename, "w", encoding="utf-8") as f:
        json.dump({"last_used_index": index}, f, indent=4)


def save_business_without_website(name, state, csv_filename="businesses_without_websites.csv"):
    file_exists = os.path.exists(csv_filename)

    with open(csv_filename, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)

        if not file_exists:
            writer.writerow(["business_name", "state"])

        writer.writerow([name, state])


def get_text_from_image(image_path):
    img = Image.open(image_path)
    text = pytesseract.image_to_string(img)
    return text.strip()


def text_exists_in_image(image_path, target_text):
    text = get_text_from_image(image_path)
    return target_text.lower() in text.lower()


def get_business_name_from_result(img, result, output_folder="temp_crops"):
    """
    Crops the detected box from the main image and OCRs it.
    Assumes the business name is near the top of the crop.
    """
    os.makedirs(output_folder, exist_ok=True)

    top = result["top"]
    bottom = result["bottom"]

    crop = img[top:bottom, :]
    crop_path = os.path.join(output_folder, f"business_crop_{result['index']}.png")
    cv2.imwrite(crop_path, crop)

    # OCR the crop
    ocr_data = pytesseract.image_to_data(Image.open(crop_path), output_type=pytesseract.Output.DICT)

    words = []
    for j in range(len(ocr_data["text"])):
        raw = str(ocr_data["text"][j]).strip()
        if not raw:
            continue

        try:
            conf = float(ocr_data["conf"][j])
        except:
            conf = -1

        if conf < 20:
            continue

        words.append({
            "text": raw,
            "top": int(ocr_data["top"][j]),
            "left": int(ocr_data["left"][j])
        })

    if not words:
        return None

    # Sort by top first, then left, and take the first line as the name
    words.sort(key=lambda w: (w["top"], w["left"]))

    first_line_top = words[0]["top"]
    line_words = [w for w in words if abs(w["top"] - first_line_top) <= 12]

    if not line_words:
        return None

    line_words.sort(key=lambda w: w["left"])
    business_name = " ".join(w["text"] for w in line_words).strip()

    return business_name if business_name else None
with sync_playwright() as p:
    browser = p.chromium.launch(headless=False,args=["--start-maximized"])  # set True if you want it hidden
    page = browser.new_page()
    new_page=browser.new_page()
    new_page.goto("https://www.google.com/maps/@34.5443485,-85.4687744,12z?entry=ttu&g_ep=EgoyMDI2MDQxNS4wIKXMDSoASAFQAw%3D%3D",wait_until="load")
    data = read_us_cities()
    print(data[0])
    New_look_up=True
    index=load_last_used_index()
    for i in range(len(data)):
        EndImgStuff()
        if New_look_up:
            pyautogui.click(1236,50)
            time.sleep(1)
            for x in range(3):
                pyautogui.click(344,153)
            pyautogui.typewrite(data[i+index]["City"])
            pyautogui.press('enter')
            time.sleep(0.6)
            for x in range(3):
                pyautogui.click(344,153)
            pyautogui.press('back')
            time.sleep(0.5)
            pyautogui.typewrite("llc")
            time.sleep(1)
            pyautogui.press('enter')
            time.sleep(1)
        New_look_up=False
        ImageStuff()
        if text_exists_in_image("EndImg.png", "You've reached the end of the list."):
            print(f"Reached end of list for {data[i]['City']}, {data[i]['State short']}")
            save_last_used_index(i)
            New_look_up = True
            continue
        template_path = r"C:\Users\Fletcher\Pictures\Screenshots\Screenshot (2).png"
        img=cv2.imread('img.png')
        img=cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
        rows = find_listing_rows(img)

        for top, bottom in rows:
            cv2.rectangle(img, (0, top), (img.shape[1]-1, bottom), (0, 255, 0), 2)
        results = check_crops_for_template(
            img,
            rows,
            template_path=template_path,
            threshold=0.75,
            output_folder="crops_debug"
        )

        for r in results:
            if not r["score"]>= 0.80:
                if r['score']>=0.30:
                    print(r)
                    business_name = get_business_name_from_result(img, r)
                    if business_name:
                        print("Business without website:", business_name, data[i+index])
                        save_business_without_website(business_name, data[i+index])
                    else:
                        print("Could not OCR business name for:", r)

            
        cv2.imwrite("debug_rows.png", img)
        time.sleep(0.7)
        click_bgr_color((94,94,94))
        for y in range(9):
            pyautogui.press('down')
    

    #pyautogui.typewrite()    
    input("Press Enter to close...")  # keeps browser open

    browser.close()