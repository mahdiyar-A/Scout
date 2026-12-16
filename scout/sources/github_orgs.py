from __future__ import annotations

from scout.runenv import env, offline as _offline
import os
from scout.sources.base import CompanyHit, DiscoveryQuery
from scout.sources._common import clean_text, offline, request


class GitHubOrgSource:
    name = 'github'

    def available(self):
        return not offline()

    def search(self, query: DiscoveryQuery):
        if not self.available() or query.limit <= 0:
            return []
        headers = {'Accept': 'application/vnd.github+json', 'User-Agent': 'ScoutHackathon/0.1'}
        if env('GITHUB_TOKEN'):
            headers['Authorization'] = 'Bearer ' + env('GITHUB_TOKEN')
        data = request(self.name, 'GET', 'https://api.github.com/search/users', params={'q': query.text + ' type:org', 'per_page': min(query.limit, 100)}, headers=headers)
        hits = []
        for index, item in enumerate(data.get('items', [])[:query.limit]):
            detail = {}
            if index < 5 and item.get('login'):
                from urllib.parse import quote
                detail = request(self.name, 'GET', 'https://api.github.com/orgs/' + quote(item['login'], safe=''), headers=headers)
            hits.append(CompanyHit(name=clean_text(detail.get('name') or item.get('login')), source=self.name, url=item.get('html_url'), website=detail.get('blog') or None, snippet=clean_text(detail.get('description'))))
        return hits
