```python
def _download_media(url, dest_dir=None):
    """https media_url se local MP4 (YouTube ko bytes chahiye).
    Size jaanch ke saath; fail par saaf error, aadhi file nahi."""
    import os
    import tempfile
    import urllib.request
    import urllib.parse
    import ipaddress
    import re

    if dest_dir is not None:
        if not isinstance(dest_dir, str):
            raise ValueError("dest_dir string hona chahiye")
        if not os.path.isdir(dest_dir):
            raise ValueError("dest_dir valid directory nahi hai")

    def _looks_numeric_host(host):
        """True agar har dot-label decimal ya 0x-hex ho (resolver IP samajh sakta hai)."""
        labels = host.split('.')
        for label in labels:
            if not label:
                return False
            if label.isdigit():
                continue
            if re.fullmatch(r'0[xX][0-9a-fA-F]+', label):
                continue
            return False
        return True

    def _validate_url(raw):
        if not isinstance(raw, str):
            raise ValueError("URL type galat hai")
        s = raw.strip()
        if not s:
            raise ValueError("URL khali hai")
        if re.search(r'[\s\x00-\x1f\x7f]', s):
            raise ValueError("URL mein invalid characters hain")
        try:
            parsed = urllib.parse.urlparse(s)
        except Exception:
            raise ValueError("URL parse nahi hua")
        if parsed.scheme.lower() != "https":
            raise ValueError("Sirf https URLs allowed hain")
        if parsed.hostname is None:
            raise ValueError("Hostname missing hai")
        try:
            _ = parsed.port
        except ValueError:
            raise ValueError("Invalid port")
        if parsed.username is not None or parsed.password is not None:
            raise ValueError("Credentials allowed nahi hain")
        host = parsed.hostname.rstrip(".").lower()

        if host == "localhost" or host.endswith(".localhost"):
            raise ValueError("Hostname blocked hai")

        # IP literal / numeric-form checks (parse aur decide alag)
        ip = None
        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            ip = None

        if ip is not None:
            if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
                ip = ip.ipv4_mapped
            if (ip.is_private or ip.is_loopback or ip.is_link_local or
                    ip.is_multicast or ip.is_reserved or ip.is_unspecified):
                raise ValueError("Hostname blocked hai")
            # public canonical IP -> allowed
        else:
            if _looks_numeric_host(host):
                raise ValueError("Hostname blocked hai")
            # DNS name -> allowed

        return urllib.parse.urlunparse((
            parsed.scheme, parsed.netloc, parsed.path or "/",
            parsed.params, parsed.query, ""
        ))

    try:
        clean_url = _validate_url(url)
    except ValueError:
        raise ValueError("media_url invalid hai")

    class CustomRedirectHandler(urllib.request.HTTPRedirectHandler):
        max_redirections = 5
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            new_clean = _validate_url(newurl)
            return super().redirect_request(req, fp, code, msg, headers, new_clean)

    MAX_SIZE = 300 * 1024 * 1024
    MIN_SIZE = 10_000

    fd, path = tempfile.mkstemp(suffix=".mp4", dir=dest_dir)
    os.close(fd)
    try:
        req = urllib.request.Request(
            clean_url, headers={"User-Agent": "channel-manager/1.0"}
        )
        opener = urllib.request.build_opener(CustomRedirectHandler)
        with opener.open(req, timeout=300) as r:
            ct = r.headers.get("Content-Type", "").lower()
            bad_ct = (
                ct.startswith("text/html") or ct.startswith("text/plain") or
                ct.startswith("application/json") or
                ct.startswith("application/xml") or ct.startswith("text/xml")
            )
            if bad_ct:
                raise ValueError("Content-type video nahi hai")

            cl = r.headers.get("Content-Length")
            if cl is not None:
                cl_int = None
                try:
                    cl_int = int(cl)
                except ValueError:
                    cl_int = None
                if cl_int is not None and cl_int > MAX_SIZE:
                    raise ValueError("File size limit exceed hui")

            total = 0
            with open(path, "wb") as f:
                while True:
                    chunk = r.read(1024 * 1024)
                    if chunk is None:
                        raise ValueError("Download stream error aaya")
                    if not isinstance(chunk, bytes):
                        raise ValueError("Download stream galat data")
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > MAX_SIZE:
                        raise ValueError("File size limit exceed hui")
                    f.write(chunk)

        if total <= MIN_SIZE:
            raise ValueError("download hui file bahut chhoti hai")
        with open(path, "rb") as f:
            header = f.read(8)
        if len(header) < 8 or header[4:8] != b"ftyp":
            raise ValueError("File valid MP4 nahi hai")

        return path
    except Exception as e:
        try:
            os.unlink(path)
        except OSError:
            pass
        if hasattr(e, "code"):
            raise ValueError(f"Download fail hua (HTTP {e.code})")
        raise ValueError("Download fail hua")
```