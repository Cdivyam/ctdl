import argparse
import requests
from urllib.parse import urlparse
import os
import xml.etree.ElementTree as ET
import time
import cv2
import numpy as np
from tqdm import tqdm
import subprocess
import json

def update_log(log_path, step):
    """Mark a step as complete in the log file."""
    log_data = {}
    if os.path.exists(log_path):
        with open(log_path, "r") as f:
            try:
                log_data = json.load(f)
            except json.JSONDecodeError:
                log_data = {}

    log_data[step] = True
    with open(log_path, "w") as f:
        json.dump(log_data, f, indent=2)

def is_step_done(log_path, step):
    """Check if a step is already complete."""
    if not os.path.exists(log_path):
        return False
    with open(log_path, "r") as f:
        try:
            log_data = json.load(f)
            return log_data.get(step, False)
        except json.JSONDecodeError:
            return False

def get_host_from_url(url: str) -> str:
    """
    Extracts the host (domain) part from a URL.
    Example: https://randomdigits.origin.com/presentation/... -> randomdigits.origin.com
    """
    parsed = urlparse(url)
    return parsed.netloc

def parse_cookie_string(cookie_str):
    """
    Convert a cookie string like 'a=1; b=2; c=3' into a dict.
    """
    cookies = {}
    if cookie_str:
        for part in cookie_str.split(";"):
            part = part.strip()
            if "=" in part:
                name, value = part.split("=", 1)
                cookies[name.strip()] = value.strip()
    return cookies

def download_resource(url, output_path, headers, cookies):
    """
    Generic downloader for any resource (video, SVG, etc.)
    """

    if os.path.exists(output_path):
        print(f"⚠️ Skipping download — file already exists: {output_path}")
        return
    
    print(f"📥 Downloading from: {url}")
    print(f"💾 Saving to: {output_path}")

    with requests.get(url, headers=headers, cookies=cookies, stream=True) as response:
        response.raise_for_status()
        with open(output_path, "wb") as f:
            for chunk in response.iter_content(chunk_size=8192):
                if chunk:
                    f.write(chunk)

    print(f"✅ Download completed: {output_path}\n")

def parse_svg_shapes(svg_path):
    """
    Parse an SVG file and extract:
    - id
    - xlink:href (as 'href')
    - in (as 'timestamp')
    
    Returns a dictionary:
    {
        'image1': {'href': '...', 'timestamp': '...'},
        'image2': {'href': '...', 'timestamp': '...'},
        ...
    }
    """
    # SVG files often use namespaces for xlink, so handle that
    ns = {'xlink': 'http://www.w3.org/1999/xlink'}

    tree = ET.parse(svg_path)
    root = tree.getroot()

    images_data = {}
    for img in root.findall(".//{http://www.w3.org/2000/svg}image", ns):
        img_id = img.get("id")
        href = img.get("{http://www.w3.org/1999/xlink}href")
        timestamp = img.get("in")
        out_time = img.get("out")

        if img_id:
            images_data[img_id] = {
                "href": href,
                "timestamp": timestamp,
                "out": out_time
            }

    return images_data

def parse_cursor_events(xml_path):
    """
    Parse a cursor_events XML file and return:
    {
        '0.0': {'x': 0.10666, 'y': 0.63634},
        '0.4': {'x': 0.10666, 'y': 0.63152},
        ...
    }
    """
    tree = ET.parse(xml_path)
    root = tree.getroot()

    cursor_data = {}

    for event in root.findall("event"):
        timestamp = event.get("timestamp")
        cursor_elem = event.find("cursor")
        if cursor_elem is not None and cursor_elem.text:
            coords = cursor_elem.text.strip().split()
            if len(coords) == 2:
                x, y = map(float, coords)
                cursor_data[timestamp] = {"x": x, "y": y}

    return cursor_data

# def generate_cursor_images(date, slide_data, cursor_data):
#     slides_dir = os.path.join(date, "slides")
#     os.makedirs(slides_dir, exist_ok=True)

#     output_log = {}

#     # Sort slides by their "in" timestamp
#     sorted_slides = sorted(
#         [(sid, float(info["timestamp"])) for sid, info in slide_data.items()],
#         key=lambda x: x[1]
#     )

#     # Convert slide_data to list of (start_time, next_start_time, slide_id)
#     slide_timeline = []
#     for i, (sid, start) in enumerate(sorted_slides):
#         end = float(sorted_slides[i + 1][1]) if i + 1 < len(sorted_slides) else float("inf")
#         slide_timeline.append((start, end, sid))

#     for ts_str, coords in cursor_data.items():
#         ts = float(ts_str)
#         x_norm, y_norm = coords["x"], coords["y"]

#         # Skip invalid coordinates
#         if x_norm < 0 or y_norm < 0:
#             continue

#         # Find current slide for this timestamp
#         slide_id = None
#         for start, end, sid in slide_timeline:
#             if start <= ts < end:
#                 slide_id = sid
#                 break
#         if not slide_id:
#             continue  # timestamp doesn’t fit any slide range

#         # Load slide image
#         slide_path = os.path.join(date, f"{slide_id}.png")
#         if not os.path.exists(slide_path):
#             print(f"⚠️ Missing slide image: {slide_path}")
#             continue

#         img = cv2.imread(slide_path)
#         h, w = img.shape[:2]

#         # Convert normalized coords (0–1) to pixel coords
#         x_px, y_px = int(x_norm * w), int(y_norm * h)

#         # Draw red cursor dot
#         cv2.circle(img, (x_px, y_px), radius=10, color=(0, 0, 255), thickness=-1)

#         # Save annotated image
#         out_path = os.path.join(slides_dir, f"{ts_str}.png")
#         cv2.imwrite(out_path, img)

#         output_log[ts_str] = {"image": slide_id, "x": x_px, "y": y_px}

#     print(f"✅ Cursor images saved in: {slides_dir}")
#     return output_log

def generate_cursor_images(date, slide_data, cursor_data):
    slides_dir = os.path.join(date, "slides")
    os.makedirs(slides_dir, exist_ok=True)

    output_log = {}

    # --- Step 1: Find global min and max dimensions ---
    dims = []
    for sid in slide_data.keys():
        slide_path = os.path.join(date, f"{sid}.png")
        if os.path.exists(slide_path):
            img = cv2.imread(slide_path)
            if img is not None:
                h, w = img.shape[:2]
                dims.append((h, w))

    if not dims:
        print("❌ No valid slides found for cursor generation.")
        return output_log

    min_h, min_w = np.min(dims, axis=0)
    max_h, max_w = np.max(dims, axis=0)
    target_h, target_w = max_h, max_w

    # Ensure even dimensions for ffmpeg
    if target_h % 2 != 0:
        target_h += 1
    if target_w % 2 != 0:
        target_w += 1

    print(f"📏 Target canvas size (even): {target_w}x{target_h}")

    # --- Step 2: Sort slides by timestamp ---
    sorted_slides = sorted(
        [(sid, float(info["timestamp"])) for sid, info in slide_data.items()],
        key=lambda x: x[1]
    )

    # Build slide timeline
    slide_timeline = []
    for i, (sid, start) in enumerate(sorted_slides):
        end = float(sorted_slides[i + 1][1]) if i + 1 < len(sorted_slides) else float("inf")
        slide_timeline.append((start, end, sid))

    # --- Step 3: Process each cursor event ---
    for ts_str, coords in tqdm(cursor_data.items(), desc="Drawing cursors"):
        ts = float(ts_str)
        x_norm, y_norm = coords["x"], coords["y"]

        if x_norm < 0 or y_norm < 0:
            continue

        # Determine active slide
        slide_id = None
        for start, end, sid in slide_timeline:
            if start <= ts < end:
                slide_id = sid
                break
        if not slide_id:
            continue

        # Load image
        slide_path = os.path.join(date, f"{slide_id}.png")
        if not os.path.exists(slide_path):
            print(f"⚠️ Missing slide image: {slide_path}")
            continue

        img = cv2.imread(slide_path)
        if img is None:
            continue

        h, w = img.shape[:2]
        x_px, y_px = int(x_norm * w), int(y_norm * h)

        # Draw red cursor
        cv2.circle(img, (x_px, y_px), radius=10, color=(0, 0, 255), thickness=-1)

        # --- Step 4: Pad to center within target size ---
        pad_top = (target_h - h) // 2
        pad_bottom = target_h - h - pad_top
        pad_left = (target_w - w) // 2
        pad_right = target_w - w - pad_left

        img_padded = cv2.copyMakeBorder(
            img, pad_top, pad_bottom, pad_left, pad_right,
            cv2.BORDER_CONSTANT, value=(0, 0, 0)
        )

        # --- Step 5: Ensure final image dimensions are even ---
        final_h, final_w = img_padded.shape[:2]
        if final_h % 2 != 0:
            img_padded = img_padded[:-1, :, :]  # remove last row
        if final_w % 2 != 0:
            img_padded = img_padded[:, :-1, :]  # remove last column

        # Save final frame
        out_path = os.path.join(slides_dir, f"{ts_str}.png")
        cv2.imwrite(out_path, img_padded)

        output_log[ts_str] = {"image": slide_id, "x": x_px, "y": y_px}

    print(f"✅ Cursor images saved in: {slides_dir}")
    return output_log

def create_video_from_slides(date, fps, slide_data):
    slides_dir = os.path.join(date, "slides")
    output_path = os.path.join(date, f"{date}_cursor_video.mp4")
    concat_file = os.path.join(date, "slides.txt")

    # Collect and sort slide frames by timestamp
    frames = []
    for f in os.listdir(slides_dir):
        if f.endswith(".png"):
            try:
                ts = float(os.path.splitext(f)[0])
                frames.append((ts, os.path.join(slides_dir, f)))
            except ValueError:
                continue

    if not frames:
        print("⚠️ No frames found in slides folder.")
        return

    frames.sort(key=lambda x: x[0])

    print(f"🧩 Building FFmpeg concat list for {len(frames)} slides...")

    with open(concat_file, "w", encoding="utf-8") as f:
        for i in tqdm(range(len(frames) - 1), desc="Writing concat list", unit="slide"):
            ts_current, path_current = frames[i]
            ts_next, _ = frames[i + 1]
            duration = max(0.01, ts_next - ts_current)  # FFmpeg requires >0 duration

            # FFmpeg expects absolute or relative paths wrapped in quotes
            f.write(f"file '{os.path.abspath(path_current)}'\n")
            f.write(f"duration {duration}\n")

        # Handle final slide using its 'out' time
        last_ts, last_path = frames[-1]
        last_id = os.path.splitext(os.path.basename(last_path))[0]

        if last_id in slide_data and slide_data[last_id].get("out"):
            out_time = float(slide_data[last_id]["out"])
            duration = max(0.01, out_time - last_ts)
        else:
            duration = 1.0  # fallback

        f.write(f"file '{os.path.abspath(last_path)}'\n")
        f.write(f"duration {duration}\n")

    print("✅ slides.txt created successfully!")

    # Build FFmpeg command
    ffmpeg_cmd = [
        "ffmpeg",
        "-f", "concat",
        "-safe", "0",
        "-i", concat_file,
        "-vf", f"fps={fps},format=yuv420p",
        "-y",
        output_path
    ]

    print("🚀 Rendering video using FFmpeg...")
    try:
        subprocess.run(ffmpeg_cmd, check=True)
        print(f"✅ Final video created successfully: {output_path}")
    except subprocess.CalledProcessError as e:
        print("❌ FFmpeg failed to create video.")
        print(e)

def merge_audio_video(date):
    """
    Merge {date}_cursor_video.mp4 (video) and {date}_video.mp4 (audio)
    into a single output: {date}.mp4 (saved in the root directory).
    """
    video_in = os.path.join(date, f"{date}_cursor_video.mp4")
    audio_in = os.path.join(date, f"{date}_video.mp4")
    output_path = f"{date}.mp4"

    if not os.path.exists(video_in):
        print(f"❌ Video file not found: {video_in}")
        return
    if not os.path.exists(audio_in):
        print(f"❌ Audio file not found: {audio_in}")
        return

    print("🎬 Merging audio and video using FFmpeg...")

    ffmpeg_cmd = [
        "ffmpeg",
        "-i", video_in,        # video input
        "-i", audio_in,        # audio input
        "-c:v", "copy",        # don’t re-encode video
        "-c:a", "aac",         # encode audio to AAC
        "-map", "0:v:0",       # take video from first input
        "-map", "1:a:0",       # take audio from second input
        "-shortest",           # stop when shorter stream ends
        "-y",                  # overwrite output if exists
        output_path
    ]

    try:
        subprocess.run(ffmpeg_cmd, check=True)
        print(f"✅ Final AV file created successfully: {output_path}")
    except subprocess.CalledProcessError as e:
        print("❌ FFmpeg merge failed.")
        print(e)

def download_file(video_url, date, cookie_str=None):
    os.makedirs(date, exist_ok=True)
    log_path = os.path.join(date, "progress_log.json")

    inter_out = os.path.join(date, date+"_video.mp4")

    host = get_host_from_url(video_url)
    headers = {
        "Host": str(host),
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:143.0) Gecko/20100101 Firefox/143.0",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.5",
        "Upgrade-Insecure-Requests": "1",
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "none",
        "Sec-Fetch-User": "?1"
    }

    cookies = parse_cookie_string(cookie_str)

    base_url = video_url.split('video')[0]

    svg_url = base_url + 'shapes.svg'
    svg_out = os.path.join(date, f"shapes.svg")

    cursor_url = base_url + 'cursor.xml'
    cursor_out = os.path.join(date, f"cursor.xml")
    
    # --- Step 1: Download shapes.svg ---
    if not is_step_done(log_path, "step1_shapes_svg"):
        print("🟢 Step 1: Downloading shapes.svg ...")
        download_resource(svg_url, svg_out, headers, cookies)
        update_log(log_path, "step1_shapes_svg")
    else:
        print("✅ Step 1 already completed. Skipping.")

    # --- Step 2: Download cursor.xml ---
    if not is_step_done(log_path, "step2_cursor_xml"):
        print("🟢 Step 2: Downloading cursor.xml ...")
        download_resource(cursor_url, cursor_out, headers, cookies)
        update_log(log_path, "step2_cursor_xml")
    else:
        print("✅ Step 2 already completed. Skipping.")

    slide_data = parse_svg_shapes(svg_out)
    cursor_data = parse_cursor_events(cursor_out)

    # Download all slides

    # --- Step 3: Parse SVG + Cursor and download slides ---
    if not is_step_done(log_path, "step3_download_slides"):
        print("🟢 Step 3: Downloading slides ...")
        for slide_id, slide_info in slide_data.items():
            href = slide_info.get("href")
            if not href:
                continue

            slide_url = base_url + href
            slide_out = os.path.join(date, f"{slide_id}.png")

            download_resource(slide_url, slide_out, headers, cookies)
        update_log(log_path, "step3_download_slides")
    else:
        print("✅ Step 3 already completed. Skipping.")
        slide_data = parse_svg_shapes(svg_out)
        cursor_data = parse_cursor_events(cursor_out)

    # --- Step 4: Download audio/video ---
    if not is_step_done(log_path, "step4_download_video"):
        print("🟢 Step 4: Downloading lecture video (audio track)...")
        download_resource(video_url, inter_out, headers, cookies)
        update_log(log_path, "step4_download_video")
    else:
        print("✅ Step 4 already completed. Skipping.")

    # --- Step 5: Generate cursor images ---
    if not is_step_done(log_path, "step5_cursor_images"):
        print("🟢 Step 5: Generating cursor-annotated images ...")
        generate_cursor_images(date, slide_data, cursor_data)
        update_log(log_path, "step5_cursor_images")
    else:
        print("✅ Step 5 already completed. Skipping.")

    # --- Step 6: Create video from slides ---
    if not is_step_done(log_path, "step6_cursor_video"):
        print("🟢 Step 6: Creating cursor video from slides ...")
        create_video_from_slides(date, 25, slide_data)
        update_log(log_path, "step6_cursor_video")
    else:
        print("✅ Step 6 already completed. Skipping.")

    # --- Step 7: Merge audio and video ---
    if not is_step_done(log_path, "step7_merge_audio_video"):
        print("🟢 Step 7: Merging cursor video with lecture audio ...")
        merge_audio_video(date)
        update_log(log_path, "step7_merge_audio_video")
    else:
        print("✅ Step 7 already completed. Skipping.")

    print("\n🎉 All steps complete! Final output ready.")

def main():
    parser = argparse.ArgumentParser(
        description="Download a file from a URL using optional cookies (semi-colon separated)."
    )
    parser.add_argument("--url", required=True, help="URL of the file to download.")
    parser.add_argument("--date", required=True, help="Date of the Lecture to be downloaded in MMDDYYYY format.")
    parser.add_argument(
        "--cookie",
        help="Cookie string (e.g. 'cookie1=value1;cookie2=value2;cookie3=value3').",
        default=None
    )

    args = parser.parse_args()
    download_file(args.url, args.date, args.cookie)

if __name__ == "__main__":
    main()
