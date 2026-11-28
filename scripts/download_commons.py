import json, os, time, urllib.request, urllib.parse, urllib.error

USER_AGENT_API = (
    'GeminXDigitalAmbush/1.0 '
    '(https://www.entreprenuitywebdesign.com; contact: r1mob2@hotmail.com)'
)
USER_AGENT_IMG = (
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
    '(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
)

RETRY_STATUSES = (429, 500, 502, 503, 504)
MAX_ATTEMPTS = 4
BASE_BACKOFF_SECONDS = 2.0


def _stable_host(url):
    """Wikimedia's rotating thumb.* host returned HTTP 400 for direct fetches in
    live testing; upload.wikimedia.org is the stable origin and returned 200."""
    return url.replace('https://thumb.wikimedia.org/', 'https://upload.wikimedia.org/')


def _fetch(url, headers, timeout, label):
    """Fetch a URL, retrying transient rate-limit/server errors with backoff."""
    delay = BASE_BACKOFF_SECONDS
    last_error = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        request = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            last_error = error
            if error.code not in RETRY_STATUSES:
                raise
            retry_after = error.headers.get('Retry-After') if error.headers else None
            wait = delay
            if retry_after:
                try:
                    wait = float(retry_after)
                except (TypeError, ValueError):
                    wait = delay
            if attempt == MAX_ATTEMPTS:
                break
            print(
                f"RETRY {label}: HTTP {error.code} attempt {attempt}/{MAX_ATTEMPTS}, "
                f"sleeping {wait:.1f}s"
            )
            time.sleep(wait)
            delay *= 2
        except urllib.error.URLError as error:
            last_error = error
            if attempt == MAX_ATTEMPTS:
                break
            print(
                f"RETRY {label}: {error.reason} attempt {attempt}/{MAX_ATTEMPTS}, "
                f"sleeping {delay:.1f}s"
            )
            time.sleep(delay)
            delay *= 2
    raise last_error if last_error else RuntimeError(f"fetch failed: {url}")


def download_commons_image(file_title, dest_path, width=1600):
    os.makedirs(os.path.dirname(os.path.abspath(dest_path)), exist_ok=True)
    if os.path.exists(dest_path) and os.path.getsize(dest_path) > 10000:
        print(f"Already cached: {dest_path}")
        return True

    clean_title = file_title if file_title.startswith("File:") else f"File:{file_title}"
    api_url = (
        "https://commons.wikimedia.org/w/api.php?action=query"
        f"&titles={urllib.parse.quote(clean_title)}"
        f"&prop=imageinfo&iiprop=url&iiurlwidth={width}&format=json"
    )

    try:
        raw = _fetch(api_url, {'User-Agent': USER_AGENT_API}, 20, f"api:{clean_title}")
        data = json.loads(raw.decode('utf-8'))
        pages = data.get('query', {}).get('pages', {})
        page = list(pages.values())[0]
        if 'imageinfo' not in page:
            print(f"Missing imageinfo for {file_title}")
            return False
        imageinfo = page['imageinfo'][0]
        thumb_url = _stable_host(imageinfo.get('thumburl') or imageinfo.get('url'))

        time.sleep(1.5)  # courteous rate limit between API and binary fetch
        binary = _fetch(
            thumb_url,
            {'User-Agent': USER_AGENT_IMG, 'Referer': 'https://commons.wikimedia.org/'},
            30,
            f"img:{clean_title}",
        )
        with open(dest_path, 'wb') as out:
            out.write(binary)

        print(f"SUCCESS: {file_title} -> {dest_path} ({os.path.getsize(dest_path)} bytes)")
        return True
    except Exception as error:
        print(f"FAIL: {file_title} - {error}")
        return False


if __name__ == "__main__":
    test_files = [
        ("File:Armado del piso radiante.jpg", "pool_downloads/canary_underfloor.jpg"),
    ]
    for title, dest in test_files:
        download_commons_image(title, dest)
        time.sleep(1.5)
