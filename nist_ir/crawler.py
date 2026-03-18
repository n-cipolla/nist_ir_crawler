import os, re, sys, time
import requests
import selfies as sf
from collections import deque
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
from typing import Tuple
from nist_ir.database import Molecule


HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}
BASE = "https://webbook.nist.gov/cgi/formula/"
PREFIX_JCAMP_LINK = "https://webbook.nist.gov"
SUFFIX_JCAMP_LINK = "&Index=0&Type=IR"


def is_allowed_prefix(prefix: str, allowed_prefixes: set[str]) -> bool:
    elements = re.findall(r'[A-Z][a-z]?', prefix)
    return all(e in allowed_prefixes for e in elements)


def link_kind(link: str) -> str:
    if "ID" in link or "InChI" in link:
        return "leaf"
    if "formula" in link:
        return "prefix"
    return "other"


def get(http, url, max_retries=3):
    for attempt in range(max_retries):
        try:
            time.sleep(0.5)
            response = http.get(url, timeout=15)
            return response
        except (requests.exceptions.ConnectionError,
                requests.exceptions.Timeout):
            if attempt == max_retries - 1:
                raise
            wait_time = (attempt + 1) * 2
            print(f"[Warning] Connection error, retrying in {wait_time}s... ({attempt + 1}/{max_retries})")
            time.sleep(wait_time)
    return None


def download_file(file_url, destination, max_retries=3):
    file_path = os.path.join(destination, file_url.split("JCAMP=")[-1].replace("&Index=0&Type=IR", ".jdx"))

    if os.path.exists(file_path):
        return False

    for attempt in range(max_retries):
        try:
            r = requests.get(file_url, headers=HEADERS, timeout=15)
            r.raise_for_status()
            with open(file_path, 'wb') as f:
                f.write(r.content)
            return True
        except (requests.exceptions.ConnectionError,
                requests.exceptions.Timeout):
            if attempt == max_retries - 1:
                print(f"[Error] Failed to download after {max_retries} attempts: {file_url}")
                return False
            wait_time = (attempt + 1) * 2
            print(f"[Warning] Download error, retrying in {wait_time}s...")
            time.sleep(wait_time)
        except Exception as e:
            print(f"[Error] Download failed: {e}")
            return False

    return False


def pubchem_from_cas(cas: str, max_retries=3) -> Tuple[float, str, str]:
    url = f"https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name/{cas}/property/CanonicalSMILES,MolecularFormula,MolecularWeight/JSON"

    for attempt in range(max_retries):
        try:
            r = requests.get(url, headers=HEADERS, timeout=10)
            if r.status_code != 200:
                return 0.0, "", ""
            props = r.json()["PropertyTable"]["Properties"][0]
            return (
                props.get("MolecularWeight"),
                props.get("ConnectivitySMILES"),    # CannoncicalSMILES in the URL returns a key ConnectivitySMILES
                props.get("MolecularFormula"),
            )
        except (requests.exceptions.ConnectionError,
                requests.exceptions.Timeout):
            if attempt == max_retries - 1:
                return 0.0, "", ""
            time.sleep((attempt + 1) * 2)
        except Exception as e:
            print(f"[Warning] PubChem error for {cas}: {e}")
            return 0.0, "", ""

    return 0.0, "", ""


def nist_crawler(session, roots, allowed_elements, data_dir, checkpoint, checkpoint_interval=50):
    http = requests.session()
    http.headers.update(HEADERS)

    visited, queue, insert_count = checkpoint.load_crawler_state()

    if not queue:
        queue = deque(roots)

    checkpoint_counter = 0

    try:
        while queue:
            prefix = queue.popleft()
            if prefix in visited:
                continue
            visited.add(prefix)

            if not is_allowed_prefix(prefix, allowed_elements):
                continue

            url = BASE + prefix

            try:
                r = get(http, url)
                r.raise_for_status()
            except requests.exceptions.RequestException:
                continue

            home_page = BeautifulSoup(r.text, "html.parser")
            for anchor in home_page.find_all("a", href=True):
                href = anchor["href"]
                kind = link_kind(href)

                if kind == "leaf":
                    full_url = urljoin(PREFIX_JCAMP_LINK, href)
                    try:
                        req = requests.get(full_url, headers=HEADERS)
                        req.raise_for_status()
                    except requests.exceptions.HTTPError:
                        continue

                    molecule_page = BeautifulSoup(req.text, "html.parser")

                    has_ir = any("#IR-Spec" in tag.get("href", "") for tag in molecule_page.find_all("a", href=True))
                    if not has_ir:
                        continue

                    final = None
                    for a_tag in molecule_page.find_all("a", href=True):
                        tag_href = a_tag["href"]
                        if "#IR-Spec" in tag_href:
                            ir_link = urljoin("https://webbook.nist.gov", tag_href)
                            result = urlparse(ir_link)
                            ID = result.query.replace("&Mask=80", "")
                            ID = ID.replace("ID=", "JCAMP=")
                            middle = result.path + "?" + ID
                            final = PREFIX_JCAMP_LINK + middle + SUFFIX_JCAMP_LINK
                            break
                    if final is None:
                        continue

                    h1 = molecule_page.find("h1", id="Top")
                    name = h1.get_text(strip=True)

                    cas_tag = molecule_page.find("strong", string=re.compile(r"CAS Registry Number"))
                    if not cas_tag:
                        continue
                    cas_number = cas_tag.parent.get_text(strip=True).split(":")[-1]

                    if download_file(final, data_dir):
                        time.sleep(1)
                    else:
                        print(f"[Error] Failed to download {final} for {cas_number} ({name})", file=sys.stderr)

                    weight, smiles, formula = pubchem_from_cas(cas_number)

                    try:
                        sf_str = sf.encoder(smiles)
                    except sf.EncoderError:
                        continue

                    existing = session.get(Molecule, cas_number)
                    if existing is None:
                        mol = Molecule(
                            cas_number=cas_number,
                            name=name,
                            download_link=final,
                            formula=formula,
                            smiles=smiles,
                            selfies=sf_str,
                            collection_method="gas",
                            molecular_weight=weight,
                        )
                        session.add(mol)
                        insert_count += 1
                        checkpoint_counter += 1

                        if insert_count % 25 == 0:
                            session.commit()
                            print(f"[DB] Inserted {insert_count}")

                        if checkpoint_counter >= checkpoint_interval:
                            session.commit()
                            checkpoint.save_crawler_state(visited, queue, insert_count)
                            checkpoint_counter = 0

                elif kind == "prefix":
                    parsed = urlparse(href)
                    next_prefix = parsed.path.split("/cgi/formula/")[-1]
                    if next_prefix and next_prefix not in visited and is_allowed_prefix(next_prefix, allowed_elements):
                        queue.append(next_prefix)

    except KeyboardInterrupt:
        print("\n[Interrupt] Saving checkpoint before exit...")
        session.commit()
        checkpoint.save_crawler_state(visited, queue, insert_count)
        raise
    except Exception as e:
        print(f"\n[Error] {e}")
        session.commit()
        checkpoint.save_crawler_state(visited, queue, insert_count)
        raise

    checkpoint.clear_crawler_state()