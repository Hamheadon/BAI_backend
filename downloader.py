import requests
import json

URL = "https://firebasestorage.googleapis.com/v0/b/test-fire-eb294.appspot.com/o/"


def download_json_from_url(bucket_path, save_path):
    """Download JSON file from a public Firebase Storage URL.

    Args:
        bucket_path (str): The path to the file in Firebase Storage. (e.g., "path/to/file.json")
        save_path (str): The local path where the file will be saved.
    """
    bucket_path = bucket_path.replace(" ", "%20")  # URL encode spaces
    bucket_path = bucket_path.replace("#", "%23")  # URL encode hash symbols
    response = requests.get(URL + bucket_path + "?alt=media")
    if response.status_code == 200:
        with open(save_path, 'w') as f:
            json.dump(response.json(), f)
        print(f"File saved to {save_path}")
        return response.json()
    else:
        raise Exception(f"Failed to download file. Status code: {response.status_code}")

download_json_from_url("secret_key.json", "s_key.json")
