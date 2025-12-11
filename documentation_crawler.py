import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
import time
from datetime import datetime

def crawl_and_parse(base_url: str, output_filename: str):
    """
    Crawls a website starting from the base_url, extracts text from all
    pages within the same domain, and saves it to a single text file.

    Args:
        base_url: The starting URL of the website to crawl.
        output_filename: The name of the file to save the consolidated text.
    """
    # Sets to keep track of URLs to visit and URLs that have already been visited.
    # Using sets provides fast lookups and avoids duplicate entries.
    urls_to_visit = {base_url}
    visited_urls = set()
    
    # A list to store the extracted text from all pages.
    all_text_content = []
    
    # Get the domain of the base URL to stay on the same website.
    domain = urlparse(base_url).netloc
    
    print(f"Starting crawl at: {base_url}")
    print(f"Will only crawl URLs on domain: {domain}")

    # The main crawling loop. Continues as long as there are URLs to visit.
    while urls_to_visit:
        # Get the next URL to process.
        current_url = urls_to_visit.pop()
        
        # If we have already visited this URL, skip it to prevent infinite loops.
        if current_url in visited_urls:
            continue
            
        print(f"Crawling: {current_url}")
        
        try:
            # Add the current URL to the set of visited URLs.
            visited_urls.add(current_url)
            
            # Make an HTTP GET request to the URL.
            response = requests.get(current_url, timeout=10)
            response.raise_for_status() # Raise an exception for bad status codes (4xx or 5xx).
            
            # Parse the HTML content of the page using BeautifulSoup.
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # --- Text Extraction ---
            # Find the main content area of the page.
            # From inspecting the site, the main documentation is inside a <main> tag.
            main_content = soup.find('article')
            
            if main_content:
                # Get all the text from the main content area.
                # 'separator' helps in maintaining some structure, and 'strip' removes whitespace.
                text = main_content.get_text(separator=' ', strip=True)
                text = text.replace(' ¶', '')  # Remove paragraph markers if present.
                # Add a header to separate content from different pages.
                page_header = f"\n\n{'='*80}\nSOURCE: {current_url}\n{'='*80}\n\n"
                all_text_content.append(page_header)
                all_text_content.append(text)
            
            # --- Link Discovery ---
            # Find all anchor (<a>) tags with an 'href' attribute.
            for link_tag in soup.find_all('a', href=True):
                href = link_tag['href']
                
                # Convert relative URLs (like '/page.html') to absolute URLs.
                absolute_url = urljoin(current_url, href)
                
                # Remove any fragments (the part after #) to avoid duplicate page crawls.
                absolute_url = absolute_url.split('#')[0]
                
                # Parse the absolute URL to check its components.
                parsed_url = urlparse(absolute_url)
                
                # Ensure the link is on the same domain and is a standard HTTP/HTTPS link.
                if parsed_url.netloc == domain and parsed_url.scheme in ['http', 'https']:
                    # Add the new, valid URL to our set of URLs to visit.
                    if absolute_url not in visited_urls and "java" not in absolute_url:
                        urls_to_visit.add(absolute_url)
                        
            # Be polite and avoid overwhelming the server.
            time.sleep(0.1)

        except requests.exceptions.RequestException as e:
            print(f"Error fetching {current_url}: {e}")
        except Exception as e:
            print(f"An unexpected error occurred for {current_url}: {e}")

    # --- File Writing ---
    print(f"\nCrawling complete. Visited {len(visited_urls)} pages.")
    print(f"Writing all content to {output_filename}...")
    
    try:
        with open(output_filename, 'w', encoding='utf-8') as f:
            f.write("".join(all_text_content))
        print("Successfully saved content.")
    except IOError as e:
        print(f"Error writing to file {output_filename}: {e}")


if __name__ == "__main__":
    # The starting URL for the documentation website.
    WEBSITE_URL = "https://google.github.io/adk-docs/"

    # Generate a timestamp for a unique filename
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    OUTPUT_FILE = f"adk_docs_content_{timestamp}.txt"

    crawl_and_parse(WEBSITE_URL, OUTPUT_FILE)
