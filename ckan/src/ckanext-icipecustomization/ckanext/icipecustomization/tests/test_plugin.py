"""
Tests for plugin.py.

Tests are written using the pytest library (https://docs.pytest.org), and you
should read the testing guidelines in the CKAN docs:
https://docs.ckan.org/en/2.9/contributing/testing.html

To write tests for your extension you should install the pytest-ckan package:

    pip install pytest-ckan

This will allow you to use CKAN specific fixtures on your tests.

For instance, if your test involves database access you can use `clean_db` to
reset the database:

    import pytest

    from ckan.tests import factories

    @pytest.mark.usefixtures("clean_db")
    def test_some_action():

        dataset = factories.Dataset()

        # ...

For functional tests that involve requests to the application, you can use the
`app` fixture:

    from ckan.plugins import toolkit

    def test_some_endpoint(app):

        url = toolkit.url_for('myblueprint.some_endpoint')

        response = app.get(url)

        assert response.status_code == 200


To temporary patch the CKAN configuration for the duration of a test you can use:

    import pytest

    @pytest.mark.ckan_config("ckanext.myext.some_key", "some_value")
    def test_some_action():
        pass
"""
import datetime
import types

import pytest

from ckan.plugins import plugin_loaded, toolkit

import ckanext.icipecustomization.plugin as plugin


@pytest.mark.ckan_config("ckan.plugins", "icipecustomization")
@pytest.mark.usefixtures("with_plugins")
def test_plugin():
    assert plugin_loaded("icipecustomization")


def test_icipe_current_year_returns_todays_year():
    assert plugin.icipe_current_year() == datetime.date.today().year


def test_icipe_current_year_follows_the_clock(monkeypatch):
    class FakeDate(datetime.date):
        @classmethod
        def today(cls):
            return cls(2031, 1, 1)

    monkeypatch.setattr(plugin, "datetime", types.SimpleNamespace(date=FakeDate))
    assert plugin.icipe_current_year() == 2031


@pytest.mark.ckan_config("ckan.plugins", "icipecustomization")
@pytest.mark.usefixtures("with_plugins")
def test_icipe_current_year_is_registered_as_template_helper():
    assert toolkit.h.icipe_current_year() == datetime.date.today().year
