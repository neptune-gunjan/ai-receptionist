from __future__ import annotations

import os
import logging
from pathlib import Path

import requests


logger = logging.getLogger(__name__)


# ============================================================
# Audio Assets Configuration
# ============================================================

BASE_DIR = Path(__file__).resolve().parent

ASSETS_DIR = BASE_DIR / "assets"


AUDIO_ASSETS = {

    # Replace URLs with your own hosted/public audio files
    "background_noise.wav":
        "https://example.com/audio/background_noise.wav",

    "keyboard_click.wav":
        "https://example.com/audio/keyboard_click.wav",

    "breath.wav":
        "https://example.com/audio/breath.wav",
}



# ============================================================
# Downloader
# ============================================================


def download_asset(
    filename: str,
    url: str,
    retries: int = 3
):

    """
    Download single audio asset.
    """

    file_path = ASSETS_DIR / filename


    if file_path.exists():

        logger.info(
            "%s already exists",
            filename
        )

        return file_path



    for attempt in range(1, retries + 1):

        try:

            logger.info(
                "Downloading %s (attempt %s)",
                filename,
                attempt
            )


            response = requests.get(
                url,
                timeout=15,
                stream=True
            )


            response.raise_for_status()



            with open(
                file_path,
                "wb"
            ) as audio_file:


                for chunk in response.iter_content(
                    chunk_size=8192
                ):

                    if chunk:

                        audio_file.write(chunk)



            logger.info(
                "Downloaded %s",
                filename
            )


            return file_path



        except Exception as error:


            logger.warning(
                "Download failed %s: %s",
                filename,
                error
            )



    logger.error(
        "Could not download %s",
        filename
    )

    return None





# ============================================================
# Download All Assets
# ============================================================


def download_all_assets():


    ASSETS_DIR.mkdir(
        parents=True,
        exist_ok=True
    )


    downloaded = []


    for filename, url in AUDIO_ASSETS.items():


        result = download_asset(
            filename,
            url
        )


        if result:

            downloaded.append(
                str(result)
            )


    return downloaded





# ============================================================
# Run
# ============================================================


if __name__ == "__main__":


    logging.basicConfig(
        level=logging.INFO
    )


    files = download_all_assets()


    print(
        "\nDownloaded assets:"
    )


    for file in files:

        print(
            file
        )               