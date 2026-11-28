"""Dočasná zkouška, že GitHub zobrazí červený výsledek testů."""
import os

import pytest


def test_github_ukaze_neuspech():
    if os.environ.get('GITHUB_ACTIONS') == 'true':
        pytest.fail('Plánovaná zkouška neúspěšného běhu na GitHubu.')
