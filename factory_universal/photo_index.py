"""Look up candidate IDs without depending on full-text search.

No past license, caption match or pixel decision is a current authorization.
Only numeric file references cross from the old job to this one.
"""
import json
import re
import sqlite3
import urllib.error
import urllib.parse


def previous_ids(db, entity, limit=40):
    if not re.fullmatch(r'Q[1-9]\d*', entity or ''):
        return []
    rows = db.execute("""SELECT manifest FROM jobs
        WHERE status='ready' AND coalesce(review_status,'pending')!='changes_requested'
          AND json_valid(manifest) AND json_extract(manifest,'$.resolved_entity_id')=?
        ORDER BY review_status='approved' DESC, rowid DESC LIMIT 12""", (entity,))
    ids = {}
    for row in rows:
        for photo in json.loads(row[0]).get('visuals', []):
            value = str(photo.get('provider_id', ''))
            audit = photo.get('pixel_verification') or {}
            if (photo.get('provider') == 'commons' and re.fullmatch('[1-9][0-9]{0,11}', value)
                    and audit.get('passed') and audit.get('photographic_screen', {}).get('passed')):
                ids[value] = None
                if len(ids) == limit:
                    return list(ids)
    return list(ids)


def previous_photos(api, entity):
    try:
        with api.connect() as db:
            ids = previous_ids(db, entity)
    except sqlite3.OperationalError:
        return []
    if not ids:
        return []
    fields = {**api.COMMONS_IMAGE_FIELDS, 'pageids': '|'.join(sorted(ids))}
    url = 'https://commons.wikimedia.org/w/api.php?' + urllib.parse.urlencode(fields)
    data = api.cache_fetch('commons-references-v1|' + fields['pageids'], lambda: api.http_json(url, timeout=14))
    return [p for p in api.commons_photo_candidates(data, 'Commons · ' + entity) if p['id'] in ids]


def linked_photos(api, source):
    """Use a different language edition only after an exact Wikidata ID match."""
    profile = source.get('entity_profile', {})
    entity = profile.get('id', '')
    name = source.get('visual_title') or profile.get('labels', {}).get('en')
    if not name or not re.fullmatch(r'Q[1-9]\d*', entity) or '|' in name:
        return []
    if urllib.parse.urlsplit(source.get('url', '')).hostname == 'en.wikipedia.org':
        return []
    def lookup():
        params = dict(action='query', titles=name, redirects=1, prop='pageprops|info',
                      ppprop='wikibase_item', format='json', formatversion=2)
        url = 'https://en.wikipedia.org/w/api.php?' + urllib.parse.urlencode(params)
        for page in api.http_json(url, timeout=12).get('query', {}).get('pages', []):
            if page.get('pageprops', {}).get('wikibase_item') == entity:
                return page.get('lastrevid')
    revision = api.cache_fetch('article-links-v1|' + entity + '|' + name, lookup)
    if not revision:
        return []
    return api.article_photo_candidates({'revision_id': revision, 'url': 'https://en.wikipedia.org/wiki/' +
                                         urllib.parse.quote(name.replace(' ', '_'))})


def galleries(profile):
    # Direct collections remain available when Wikimedia's full-text index
    # returns cirrussearch-too-busy-error. Membership alone never scores.
    return {
        'neutron star': ('Pulsar wind nebulae', 'Supernova remnants', 'Magnetars'),
        'pulsar': ('Pulsar wind nebulae', 'Crab Pulsar', 'Vela Pulsar'),
        'magnetar': ('Soft gamma repeaters', 'Anomalous X-ray pulsars'),
        'black hole': ('X-ray binaries', 'Stellar black holes', 'Black hole candidates'),
        'supernova': ('Supernova remnants', 'Cassiopeia A', 'Crab Nebula'),
        'supernova remnant': ('Cassiopeia A', 'Crab Nebula', 'Veil Nebula'),
        'galaxy': ('Spiral galaxies', 'Elliptical galaxies', 'Irregular galaxies'),
        'nebula': ('Emission nebulae', 'Planetary nebulae', 'Reflection nebulae'),
    }.get(profile.get('name', '').casefold(), ())


def optional(api, lookup):
    try:
        return lookup()
    except (urllib.error.HTTPError, api.WikiServiceError) as error:
        if getattr(error, 'code', None) in (429, 503):
            raise
    except (OSError, ValueError):
        pass
    return []


def supports_stock(api, profile, slots):
    """Generic stock must not identify a person, a particular place or a telescope observation."""
    if not slots or not profile.get('id') or not profile.get('name') or profile.get('kind') == 'human':
        return False
    if (api.named_place_subject(profile) or api.named_landmark(profile) or api.named_astronomical_subject(profile)
            or api.compact_object(profile) or api.black_hole_subject(profile)):
        return False
    if any(s.get('cosmology') or s.get('stellar_scene') or s.get('operation') or
           s.get('occupation_scene') or s.get('visual_targets') for s in slots):
        return False
    return not re.search(r'\b(?:astronom\w*|supernov\w*|galax\w*|asteroid\w*|pulsar\w*|magnetar\w*|'
                         r'planet\w*|comet\w*|nebul\w*|stellar|stars?|telescope\w*|eclipse\w*|spacecraft|'
                         r'moon|constellation|universe|cosmolog\w*)\b',
                         profile['name'] + ' ' + profile.get('visual_description', ''), re.I)
