"""Bounded, text-only access to the public-domain BLS Occupational Outlook Handbook."""

import hashlib
import re
import urllib.parse
import urllib.request
from html.parser import HTMLParser

BASE = 'https://www.bls.gov'
INDEX = '/ooh/a-z-index.htm'
PROFILE = re.compile(r'/ooh/[a-z-]+/(?!home\.htm)[a-z0-9-]+\.htm')
LICENSE = 'https://www.bls.gov/ooh/about/disclaimer.htm'
USER_AGENT = 'UniversalShortFactory/1.0 (https://studio.hodor.com.pl/; educational video research)'


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, new_url):
        return None


def read_html(path):
    if path != INDEX and not PROFILE.fullmatch(path):
        raise ValueError('Invalid occupational source path')
    request = urllib.request.Request(BASE + path, headers={'User-Agent': USER_AGENT})
    with urllib.request.build_opener(NoRedirect).open(request, timeout=15) as response:
        if response.headers.get_content_type() != 'text/html':
            raise ValueError('Unexpected occupational source format')
        payload = response.read(2_000_001)
    if len(payload) > 2_000_000:
        raise ValueError('Occupational source exceeds the size limit')
    return payload.decode('utf-8')


class Catalog(HTMLParser):
    def __init__(self):
        super().__init__()
        self.path = None
        self.label = []
        self.entries = {}

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            href = dict(attrs).get('href') or ''
            self.path = href if PROFILE.fullmatch(href) else None
            self.label = []

    def handle_data(self, data):
        if self.path:
            self.label.append(data)

    def handle_endtag(self, tag):
        if tag == 'a' and self.path:
            label = ' '.join(''.join(self.label).split())
            if label:
                self.entries.setdefault(label.casefold(), {})[self.path] = label
            self.path = None


def catalog():
    parser = Catalog()
    parser.feed(read_html(INDEX))
    return parser.entries


def subject(topic):
    match = re.fullmatch(r'what (?:do|does) (.+) do|(?:the )?(?:job )?duties of (.+)',
                         ' '.join(topic.casefold().strip().rstrip('?').split()))
    return next(group for group in match.groups() if group) if match else ''


def article(path, label, parse_paragraphs):
    html = read_html(path)
    duties = re.search(r'<div id="tab-2">(.+?)<div id="tab-3">', html, re.S)
    heading = re.search(r'<h1[^>]*>(.+?)</h1>', html, re.S)
    if not duties or not heading:
        return {}
    title = parse_paragraphs('<p>' + heading[1] + '</p>')
    text = parse_paragraphs(duties[1])
    if not title or len(text) < 220:
        return {}
    return {
        'title': title, 'text': text, 'visual_title': label,
        'url': BASE + path, 'source_type': 'government occupation',
        'source_sha256': hashlib.sha256(text.encode()).hexdigest(),
        'authors': 'U.S. Bureau of Labor Statistics', 'license': 'Public domain',
        'license_url': LICENSE,
    }
