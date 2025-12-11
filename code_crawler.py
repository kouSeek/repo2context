import streamlit as st
import requests
import re
import zipfile
import io
import os
import datetime
from secret import GIT_TOEKN
from streamlit_tree_select import tree_select

# --- CONSTANTS ---
# A list of extensions that are usually relevant for LLM context.
# We use this to decide what to pre-select in the dropdown.
RELEVANT_EXTENSIONS = {
    '.py', '.java', '.json', '.js', '.html', '.css'
}
# RELEVANT_EXTENSIONS = {
#     '.py', '.js', '.jsx', '.ts', '.tsx', '.java', '.c', '.cpp', '.h', '.hpp',
#     '.cs', '.go', '.rs', '.rb', '.php', '.swift', '.kt', '.scala', '.m', '.mm',
#     '.html', '.css', '.scss', '.sql', '.sh', '.bash', '.zsh', '.bat', '.ps1',
#     '.md', '.json', '.yaml', '.yml', '.toml', '.xml', '.gradle', '.properties',
#     'Dockerfile', 'Makefile', 'Gemfile', 'package.json'
# }

# --- HELPER FUNCTIONS ---

def parse_github_url(url):
    pattern = r"github\.com/([^/]+)/([^/]+)"
    match = re.search(pattern, url)
    if not match:
        return None, None
    owner, repo = match.groups()
    return owner, repo

@st.cache_data(show_spinner=False)
def download_repo(owner, repo, token=None):
    headers = {"Authorization": f"token {token}"} if token else {}

    api_url = f"https://api.github.com/repos/{owner}/{repo}"
    r = requests.get(api_url, headers=headers)

    if r.status_code == 403:
        return None, "Rate Limit Exceeded. Please provide a GitHub Token."
    if r.status_code != 200:
        return None, f"Error finding repo: {r.status_code}"

    default_branch = r.json().get("default_branch", "main")
    zip_url = f"https://api.github.com/repos/{owner}/{repo}/zipball/{default_branch}"
    r = requests.get(zip_url, headers=headers, stream=True)

    if r.status_code != 200:
        return None, f"Error downloading zip: {r.status_code}"

    file_map = {}
    try:
        with zipfile.ZipFile(io.BytesIO(r.content)) as z:
            all_names = z.namelist()
            if not all_names: return {}, None
            root_folder = all_names[0].split('/')[0] + '/'

            for filename in all_names:
                if filename.endswith('/'): continue

                # Clean path
                clean_path = filename
                if clean_path.startswith(root_folder):
                    clean_path = clean_path[len(root_folder):]

                try:
                    # check for binary content simply by decoding
                    content = z.read(filename).decode('utf-8')
                    file_map[clean_path] = content
                except UnicodeDecodeError:
                    continue # Skip binary files
    except Exception as e:
        return None, f"Error unzipping: {str(e)}"

    return file_map, None

def get_available_extensions(file_paths):
    """Scans all file paths and returns a set of extensions."""
    exts = set()
    for path in file_paths:
        base_name = os.path.basename(path)
        if '.' in base_name:
            # Standard extension (e.g., .py, .tar.gz -> .gz)
            # For simplicity, we take the last part. 
            # If you want .d.ts, logic needs to be more complex, but standard split is usually fine.
            _, ext = os.path.splitext(base_name)
            if ext:
                exts.add(ext)
        else:
            # No extension (e.g., Dockerfile, Makefile, LICENSE)
            # We treat the whole filename as the "extension" for filtering purposes
            exts.add(base_name)
    return sorted(list(exts))

def build_tree_structure(paths, repo_name):
    """Builds a tree structure with a root node for the repo."""
    # Initialize the tree with the root folder of the repository
    tree = [{
        "label": repo_name,
        "value": repo_name,
        "showCheckbox": True,
        "children": []
    }]

    for path in paths:
        parts = path.split("/")
        # Start from the children list of the root node
        current_level = tree[0]["children"]
        current_path_prefix = repo_name

        for i, part in enumerate(parts):
            current_path_prefix += "/" + part
            node_value = current_path_prefix

            existing = next((node for node in current_level if node["value"] == node_value), None)

            if existing:
                current_level = existing.get("children", [])
            else:
                new_node = {
                    "label": part,
                    "value": node_value,
                    "showCheckbox": True
                }
                if i < len(parts) - 1:
                    new_node["children"] = []
                    current_level.append(new_node)
                    current_level = new_node["children"]
                else:
                    current_level.append(new_node)
    return tree

def remove_license_header(code, extension):
    lines = code.split('\n')
    cleaned_lines = []
    header_ended = False
    comment_chars = ['#', '//', '/*', '*', '<!--']

    for line in lines:
        if header_ended:
            cleaned_lines.append(line)
            continue
        stripped = line.strip()
        if not stripped:
            continue

        is_comment = any(stripped.startswith(c) for c in comment_chars)
        if is_comment:
            lower = stripped.lower()
            if any(x in lower for x in ["copyright", "license", "apache", "mit"]):
                continue
            if extension in ['.py'] and "import" in lower:
                header_ended = True
                cleaned_lines.append(line)
                continue
            continue

        header_ended = True
        cleaned_lines.append(line)
    return '\n'.join(cleaned_lines)

# --- APP UI ---

st.set_page_config(page_title="Repo2Prompt Smart", layout="wide")
st.title("⚡ GitHub Repo to LLM Context")

if "repo_data" not in st.session_state:
    st.session_state["repo_data"] = {}
if "expanded_nodes" not in st.session_state:
    st.session_state["expanded_nodes"] = []

# Inputs
col1, col2, col3 = st.columns([3, 1, 1])
with col1:
    repo_url = st.text_input("Repo URL",
                             value="https://github.com/google/adk-python",
                             placeholder="https://github.com/user/repo"
                             )
with col2:
    auth_token = st.text_input("Token (Optional)", type="password",
                               value=GIT_TOEKN,
                               help="Needed for private repos")
with col3:
    st.write("")
    fetch_btn = st.button("Fetch Repo", type="primary", use_container_width=True)

# Processing
if fetch_btn and repo_url:
    owner, repo = parse_github_url(repo_url)
    if not owner:
        st.error("Invalid URL")
    else:
        with st.spinner("Downloading and analyzing repository..."):
            data, error = download_repo(owner, repo, auth_token)
            if error:
                st.error(error)
            else:
                st.session_state["repo_data"] = data
                st.session_state["repo_name"] = repo
                st.session_state["expanded_nodes"] = []
                st.success("Repo downloaded locally!")

# If data exists, show the UI
if st.session_state["repo_data"]:
    data = st.session_state["repo_data"]
    all_paths = sorted(list(data.keys()))

    # --- CALCULATE AVAILABLE EXTENSIONS ---
    available_exts = get_available_extensions(all_paths)

    # Determine which ones to check by default (Intersection of Available & Relevant)
    # We also check if specific filenames (like Dockerfile) are in our relevant set
    default_selections = [
        ext for ext in available_exts 
        if ext in RELEVANT_EXTENSIONS 
        or (ext.startswith('.') and ext in RELEVANT_EXTENSIONS)
    ]

    st.divider()

    col_tree, col_config = st.columns([2, 1])

    with col_config:
        st.subheader("Configuration")

        # 1. SMART EXTENSION SELECTOR
        selected_extensions = st.multiselect(
            "Include File Types",
            options=available_exts,
            default=default_selections,
            help="We pre-selected common code formats found in this repo."
        )

        # 2. Regex
        exclude_pattern = st.text_input(
            "Exclude Pattern (Regex)",
            value="lock|node_modules|dist|build|test|__pycache__"
        )

        # 3. License
        strip_licenses = st.checkbox("Strip License Headers", value=True)

        st.write("---")
        if st.button("Expand All Folders"):
            folders = set()
            for p in all_paths:
                if '/' in p:
                    folders.update([st.session_state['repo_name'] + '/' + p.rsplit('/', i)[0] for i in range(p.count('/') + 1, 0, -1)])
            st.session_state["expanded_nodes"] = list(folders) + [st.session_state['repo_name']]

        if st.button("Collapse All Folders"):
            st.session_state["expanded_nodes"] = []

    with col_tree:
        st.subheader("File Selection Tree")
        tree_structure = build_tree_structure(all_paths, st.session_state.get("repo_name", "repo"))

        return_val = tree_select(
            tree_structure,
            expanded=st.session_state["expanded_nodes"],
            checked=[],
            only_leaf_checkboxes=False,
            no_cascade=False,
            key="tree_val"
        )

    # --- GENERATION LOGIC ---
    checked_nodes = set(return_val["checked"])
    repo_name = st.session_state.get("repo_name", "repo")

    final_files = []

    for path, content in data.items():
        # Check if the file path (prefixed with repo name) or the root is checked
        full_path_in_tree = f"{repo_name}/{path}"
        is_selected = full_path_in_tree in checked_nodes or repo_name in checked_nodes

        if not is_selected: continue

        # EXTENSION CHECK
        base_name = os.path.basename(path)
        _, ext = os.path.splitext(base_name)

        # Logic: matches extension (.py) OR matches exact filename (Dockerfile)
        # matches if the extension is in selected list, or if the whole filename is in selected list
        # We need to handle the case where file has no extension
        match_ext = ext if ext else base_name

        if match_ext not in selected_extensions:
            continue

        # REGEX CHECK
        if exclude_pattern and re.search(exclude_pattern, path):
            continue

        final_files.append((path, content))

    st.divider()

    if st.button("Generate Final Context File", type="primary", use_container_width=True):
        if not final_files:
            st.warning("No files matched your selection criteria.")
        else:
            output_lines = []

            output_lines.append("Directory Structure:")
            for p, _ in final_files:
                output_lines.append(p)
            output_lines.append("\n" + "="*50 + "\n")

            for path, content in final_files:
                processed_content = content
                if strip_licenses:
                    processed_content = remove_license_header(content, path.split('.')[-1])

                output_lines.append(f"File: {path}")
                output_lines.append("```")
                output_lines.append(processed_content)
                output_lines.append("\n" + "```" + "\n")

            FINAL_TEXT = "\n".join(output_lines)

            char_length = len(FINAL_TEXT)
            approx_token_size = int(char_length / 3)

            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")

            st.info(f"Approx. Token Size: **{approx_token_size:,}** tokens (`{char_length:,}` characters)")

            st.download_button(
                label="💾 Download Context.txt",
                data=FINAL_TEXT,
                file_name=f"{st.session_state.get('repo_name', 'repo')}_context_{timestamp}.txt",
                mime="text/plain",
                use_container_width=True
            )

            st.code(FINAL_TEXT, height=500, language=None)
