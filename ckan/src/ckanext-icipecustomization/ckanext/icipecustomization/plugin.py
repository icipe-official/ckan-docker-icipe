import datetime

import ckan.plugins as plugins
import ckan.plugins.toolkit as toolkit
from ckan.lib.plugins import DefaultTranslation


def icipe_current_year():
    """Return the current year, used for the footer copyright line."""
    return datetime.date.today().year


class IcipecustomizationPlugin(plugins.SingletonPlugin, DefaultTranslation):
    plugins.implements(plugins.IConfigurer)
    plugins.implements(plugins.ITemplateHelpers)
    # ITranslation: the catalog in i18n/ renames CKAN's own strings to the
    # icipe terms (Projects, Themes, Platforms). DefaultTranslation supplies
    # the directory (i18n/) and the domain (ckanext-icipecustomization).
    # See scripts/build_catalogs.py and docs/specs/0002.
    plugins.implements(plugins.ITranslation)

    # IConfigurer

    def update_config(self, config_):
        toolkit.add_template_directory(config_, "templates")
        toolkit.add_public_directory(config_, "public")
        toolkit.add_resource("assets", "icipecustomization")

    # ITemplateHelpers

    def get_helpers(self):
        return {"icipe_current_year": icipe_current_year}
