import datetime

import ckan.plugins as plugins
import ckan.plugins.toolkit as toolkit
from ckan.lib.plugins import DefaultTranslation

from ckanext.icipecustomization import download_gate


def icipe_current_year():
    """Return the current year, used for the footer copyright line."""
    return datetime.date.today().year


def icipe_download_gate_preview(resource):
    """True when previews of this resource must solve the download gate first.

    Only for visitors who are not logged in (or not active), and only for
    uploaded files. See docs/specs/0004.
    """
    return bool(
        download_gate.settings["enabled"]
        and resource
        and resource.get("url_type") == "upload"
        and not download_gate._is_exempt_user()
    )


class IcipecustomizationPlugin(plugins.SingletonPlugin, DefaultTranslation):
    plugins.implements(plugins.IConfigurer)
    plugins.implements(plugins.ITemplateHelpers)
    # ITranslation: the catalog in i18n/ renames CKAN's own strings to the
    # icipe terms (Projects, Themes, Platforms). DefaultTranslation supplies
    # the directory (i18n/) and the domain (ckanext-icipecustomization).
    # See scripts/build_catalogs.py and docs/specs/0002.
    plugins.implements(plugins.ITranslation)
    # Download gate (docs/specs/0004).
    plugins.implements(plugins.IConfigDeclaration)
    plugins.implements(plugins.IConfigurable)
    plugins.implements(plugins.IMiddleware, inherit=True)
    plugins.implements(plugins.IBlueprint)

    # IConfigurer

    def update_config(self, config_):
        toolkit.add_template_directory(config_, "templates")
        toolkit.add_public_directory(config_, "public")
        toolkit.add_resource("assets", "icipecustomization")

    # ITemplateHelpers

    def get_helpers(self):
        return {
            "icipe_current_year": icipe_current_year,
            "icipe_download_gate_preview": icipe_download_gate_preview,
        }

    # IConfigDeclaration

    def declare_config_options(self, declaration, key):
        gate = key.ckanext.icipe.download_gate
        declaration.annotate("icipe download gate (docs/specs/0004)")
        declaration.declare_bool(gate.enabled, True)
        declaration.declare(gate.secret, "")
        # Kept as text and checked by download_gate.check_settings, so a bad
        # value stops startup with an error that names the setting.
        declaration.declare(gate.pass_ttl, str(download_gate.DEFAULT_PASS_TTL))
        declaration.declare(
            gate.difficulty, str(download_gate.DEFAULT_DIFFICULTY)
        )

    # IConfigurable

    def configure(self, config_):
        # Runs for the web app, every ckan CLI command and the test runner.
        download_gate.configure(config_)

    # IMiddleware

    def make_middleware(self, app, config_):
        if not hasattr(app, "before_request"):
            raise download_gate.DownloadGateConfigError(
                "icipecustomization must wrap the Flask app to register the "
                "download gate; another IMiddleware plugin listed before it "
                "replaced the app."
            )
        # Registered after CKAN's ckan_before_request, so current_user is
        # already loaded when the gate runs.
        app.before_request(download_gate.gate)
        return app

    # IBlueprint

    def get_blueprint(self):
        return [download_gate.blueprint]
