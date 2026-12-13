"""Realistic Brilliant Directories Solution Center HTML + screenshot fixtures for offline & reproducible tests."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FixturePage:
    url: str
    lastmod: str
    category: str
    folder: str
    html: str


# Simulated Vision descriptions keyed by image URL (used when LLM_PROVIDER=mock or offline)
FIXTURE_IMAGE_DESCRIPTIONS: dict[str, tuple[str, str | None]] = {
    "https://support.brilliantdirectories.com/images/design-logo-settings.png": (
        "Admin panel -> Settings -> Design Settings -> General tab. Shows 'Website Logo' upload box, recommended PNG/SVG format, and 'Max Logo Width (px): 280' input field with a blue 'Save Settings' button.",
        None,
    ),
    "https://support.brilliantdirectories.com/images/stripe-api-keys.png": (
        "Finance -> Payment Settings -> Gateway Configuration screen. Shows Gateway dropdown set to 'Stripe', fields for 'Publishable Key (pk_live_...)' and 'Secret Key (sk_live_...)', plus 'Webhook Signing Secret' and 'Test Mode' toggle.",
        None,
    ),
    "https://support.brilliantdirectories.com/images/refund-transaction-modal.png": (
        "Finance -> Transaction History -> Action dropdown -> 'Issue Refund' modal. Displays 'Refund Amount' box, 'Partial Refund' radio option, 'Reason Note' field, and 'Confirm Refund in Stripe' button.",
        None,
    ),
    "https://support.brilliantdirectories.com/images/search-sidebar-widget.png": (
        "Toolbox -> Widget Manager -> 'Bootstrap Theme - Search - Member Search' settings. Highlights toggles for 'Show Category Dropdown', 'Show Sub-Category Filter', 'Location Radius (Miles/KM)', and 'Enable Keyword Autocomplete'.",
        None,
    ),
    "https://support.brilliantdirectories.com/images/smtp-mailgun-config.png": (
        "Settings -> General Settings -> Email Settings tab. Shows 'SMTP Relay Host' set to smtp.mailgun.org, Port '587', 'TLS Encryption' enabled, and 'Send Test Email' button.",
        None,
    ),
    "https://support.brilliantdirectories.com/images/mobile-responsive-toggle.png": (
        "Settings -> Design Settings -> Additional Settings. Shows 'Mobile Sticky Header' toggle, 'Hide Sidebar on Mobile (<768px)' switch, and 'Mobile Search Bar Position: Top'.",
        None,
    ),
    "https://support.brilliantdirectories.com/images/webhook-zapier-endpoint.png": (
        "Developer Hub -> Webhooks screen. Displays 'Member Sign Up' and 'Lead Submitted' event checkboxes, 'Webhook Target URL' field, and 'JSON Payload Preview' drawer.",
        None,
    ),
    "https://support.brilliantdirectories.com/images/blurry-legacy-screen.png": (
        "Partially cropped legacy settings dialog showing a checkbox labeled 'Enable Legacy Filter'.",
        "Low-resolution screenshot: secondary label below the checkbox is illegible.",
    ),
}


BASE_FIXTURES: list[FixturePage] = [
    FixturePage(
        url="https://support.brilliantdirectories.com/support/solutions/articles/12000001001-upload-website-logo",
        lastmod="2026-11-15",
        category="Design & Branding",
        folder="Logo & Header",
        html="""
        <html><body>
        <nav class="site-nav"><a href="/">Home</a><a href="/pricing">Pricing</a></nav>
        <main class="article-body">
          <div class="breadcrumbs">Design &amp; Branding &gt; Logo &amp; Header</div>
          <h1>How to Upload and Resize Your Website Logo</h1>
          <h2>Prerequisites</h2>
          <p>Before uploading a logo, prepare a transparent PNG or SVG file under 2 MB.</p>
          <h2>Uploading the Main Logo</h2>
          <ol>
            <li>Log into your Brilliant Directories Admin Dashboard.</li>
            <li>Navigate to <strong>Settings &rarr; Design Settings</strong>.</li>
            <li>Stay on the <strong>General</strong> tab and locate the Website Logo section.</li>
            <li>Click <strong>Upload Image</strong>, select your logo, and click <strong>Save Settings</strong>.</li>
          </ol>
          <img src="https://support.brilliantdirectories.com/images/design-logo-settings.png"
               alt="Design Settings Website Logo Upload Screen" />
          <h2>Logo Size Limits</h2>
          <table>
            <thead><tr><th>Setting</th><th>Default Value</th><th>Notes</th></tr></thead>
            <tbody>
              <tr><td>Max Logo Width</td><td>280 px</td><td>Visible in General tab</td></tr>
              <tr><td>Mobile Logo Height</td><td>48 px</td><td>Auto-scales below 768px</td></tr>
            </tbody>
          </table>
        </main>
        <footer>Copyright Brilliant Directories</footer>
        </body></html>
        """,
    ),
    FixturePage(
        url="https://support.brilliantdirectories.com/support/solutions/articles/12000002001-connect-stripe-payments",
        lastmod="2026-11-20",
        category="Payments & Billing",
        folder="Payment Gateways",
        html="""
        <html><body>
        <nav class="site-nav">Nav</nav>
        <main class="article-body">
          <div class="breadcrumbs">Payments &amp; Billing &gt; Payment Gateways</div>
          <h1>How to Connect Stripe as Your Payment Gateway</h1>
          <h2>Supported Gateways</h2>
          <p>Brilliant Directories supports Stripe, PayPal Payments Pro, Authorize.net, and Braintree natively for member subscriptions and one-time payments.</p>
          <h2>Configuration Steps</h2>
          <ol>
            <li>Open <strong>Finance &rarr; Payment Settings</strong> in the Admin panel.</li>
            <li>Select <strong>Stripe</strong> from the Gateway dropdown.</li>
            <li>Paste your Publishable Key, Secret Key, and Webhook Signing Secret from your Stripe Dashboard.</li>
            <li>Toggle <strong>Test Mode</strong> off when ready to accept live cards, then click <strong>Save Gateway Settings</strong>.</li>
          </ol>
          <img src="https://support.brilliantdirectories.com/images/stripe-api-keys.png"
               alt="Stripe API Keys Configuration" />
          <h2>Troubleshooting Failed Payments</h2>
          <p>If charges fail with <code>webhook_signature_invalid</code>, regenerate the Webhook Signing Secret in Stripe and update Payment Settings. Ensure your site uses HTTPS.</p>
        </main>
        <footer>Footer</footer>
        </body></html>
        """,
    ),
    FixturePage(
        url="https://support.brilliantdirectories.com/support/solutions/articles/12000002002-issuing-refunds",
        lastmod="2026-11-18",
        category="Payments & Billing",
        folder="Refunds & Invoices",
        html="""
        <html><body>
        <main class="article-body">
          <div class="breadcrumbs">Payments &amp; Billing &gt; Refunds &amp; Invoices</div>
          <h1>How to Issue Full or Partial Member Refunds</h1>
          <h2>Issuing a Refund in Admin</h2>
          <ol>
            <li>Go to <strong>Finance &rarr; Transaction History</strong>.</li>
            <li>Locate the paid invoice and click <strong>Actions &rarr; Issue Refund</strong>.</li>
            <li>Choose full or partial refund amount, enter an internal note, and confirm.</li>
          </ol>
          <img src="https://support.brilliantdirectories.com/images/refund-transaction-modal.png"
               alt="Issue Refund Modal" />
          <h2>Refund Policy Timing</h2>
          <p>Card refunds settle to the customer's bank within 5 to 10 business days depending on the issuing bank. Platform subscription cancellations do not automatically refund prior billing cycles unless approved by billing staff.</p>
        </main>
        </body></html>
        """,
    ),
    FixturePage(
        url="https://support.brilliantdirectories.com/support/solutions/articles/12000003001-search-filters-configuration",
        lastmod="2026-11-22",
        category="Search & Directory",
        folder="Search Modules",
        html="""
        <html><body>
        <main class="article-body">
          <div class="breadcrumbs">Search &amp; Directory &gt; Search Modules</div>
          <h1>Configuring Member and Product Search Filters</h1>
          <h2>Built-In Search Filters</h2>
          <p>Brilliant Directories provides built-in filtering by Top-Level Category, Sub-Category, Sub-Sub-Category, Location/Radius, and Keyword Autocomplete without custom code.</p>
          <img src="https://support.brilliantdirectories.com/images/search-sidebar-widget.png"
               alt="Search Sidebar Widget Settings" />
          <h2>Custom Attribute Faceted Filters</h2>
          <p>Built-in search widgets support up to 3 category levels plus location and keyword. Multi-select custom attribute faceted filters (such as price range sliders or multi-tag AND/OR facets) require custom widget customization or the Custom Search Form add-on.</p>
          <h2>Limitations</h2>
          <p>Native search uses MySQL full-text and indexed columns; semantic AI vector search and typo-tolerant natural-language queries are not available out of the box.</p>
        </main>
        </body></html>
        """,
    ),
    FixturePage(
        url="https://support.brilliantdirectories.com/support/solutions/articles/12000003002-mobile-ux-settings",
        lastmod="2026-11-12",
        category="Design & Branding",
        folder="Mobile Experience",
        html="""
        <html><body>
        <main class="article-body">
          <div class="breadcrumbs">Design &amp; Branding &gt; Mobile Experience</div>
          <h1>Optimizing Mobile Navigation and Search Layout</h1>
          <h2>Built-In Mobile Settings</h2>
          <p>Under <strong>Settings &rarr; Design Settings &rarr; Additional Settings</strong>, admins can toggle Mobile Sticky Header, move the search bar to the top on mobile viewports, and collapse sidebars below 768px.</p>
          <img src="https://support.brilliantdirectories.com/images/mobile-responsive-toggle.png"
               alt="Mobile Responsive Toggle Settings" />
          <h2>Custom Mobile App Views</h2>
          <p>Progressive Web App (PWA) install prompts and offline caching are not built-in features and require custom development.</p>
        </main>
        </body></html>
        """,
    ),
    FixturePage(
        url="https://support.brilliantdirectories.com/support/solutions/articles/12000004001-email-smtp-setup",
        lastmod="2026-11-10",
        category="Email & Notifications",
        folder="Deliverability",
        html="""
        <html><body>
        <main class="article-body">
          <div class="breadcrumbs">Email &amp; Notifications &gt; Deliverability</div>
          <h1>Configuring Custom SMTP and Order Notification Emails</h1>
          <h2>SMTP Setup</h2>
          <p>Navigate to <strong>Settings &rarr; General Settings &rarr; Email Settings</strong> to configure SendGrid, Mailgun, or Amazon SES over port 587 with TLS.</p>
          <img src="https://support.brilliantdirectories.com/images/smtp-mailgun-config.png"
               alt="SMTP Mailgun Configuration" />
          <h2>Built-In Email Templates</h2>
          <p>Brilliant Directories includes editable email templates for member signups, password resets, payment receipts, and lead notifications under <strong>Emails &rarr; Email Templates</strong>. Custom multi-step SMS or WhatsApp order tracking workflows require external integrations like Twilio via webhooks.</p>
        </main>
        </body></html>
        """,
    ),
    FixturePage(
        url="https://support.brilliantdirectories.com/support/solutions/articles/12000005001-webhooks-and-rest-api",
        lastmod="2026-11-25",
        category="Developer Hub",
        folder="API & Webhooks",
        html="""
        <html><body>
        <main class="article-body">
          <div class="breadcrumbs">Developer Hub &gt; API &amp; Webhooks</div>
          <h1>Using Webhooks and the REST API v2</h1>
          <h2>Available Webhook Events</h2>
          <p>Under <strong>Developer Hub &rarr; Webhooks</strong>, you can send JSON payloads on Member Sign Up, Member Updated, Order Completed, and Lead Submitted events to Zapier, Make, or custom endpoints.</p>
          <img src="https://support.brilliantdirectories.com/images/webhook-zapier-endpoint.png"
               alt="Webhook Configuration Screen" />
          <h2>REST API Capabilities</h2>
          <p>REST API v2 supports authenticated CRUD operations on member records, posts, and leads using an API Token. GraphQL endpoints and real-time WebSocket streaming are not supported.</p>
        </main>
        </body></html>
        """,
    ),
    FixturePage(
        url="https://support.brilliantdirectories.com/support/solutions/articles/12000006001-membership-plans-upgrades",
        lastmod="2026-11-05",
        category="Members & Plans",
        folder="Membership Plans",
        html="""
        <html><body>
        <main class="article-body">
          <div class="breadcrumbs">Members &amp; Plans &gt; Membership Plans</div>
          <h1>Managing Membership Plans, Upgrades, and Cancellations</h1>
          <h2>Upgrading or Downgrading a Plan</h2>
          <p>Members can switch plans from their Member Dashboard under <strong>Manage Account &rarr; Billing Details</strong>. Prorated upgrades charge the difference immediately when enabled in Finance &rarr; Membership Plans.</p>
          <h2>Cancelling a Subscription</h2>
          <p>Admins can cancel a member's recurring subscription under <strong>Members &rarr; Search Members &rarr; Actions &rarr; Billing &rarr; Cancel Subscription</strong>. Cancelling stops future renewals immediately.</p>
        </main>
        </body></html>
        """,
    ),
    FixturePage(
        url="https://support.brilliantdirectories.com/support/solutions/articles/12000007001-custom-domain-ssl",
        lastmod="2026-10-28",
        category="Setup & Domains",
        folder="DNS & SSL",
        html="""
        <html><body>
        <main class="article-body">
          <div class="breadcrumbs">Setup &amp; Domains &gt; DNS &amp; SSL</div>
          <h1>Connecting a Custom Domain and Enabling Free SSL</h1>
          <h2>DNS Records</h2>
          <p>Point your root A record to the platform IP shown in <strong>Settings &rarr; Domain Manager</strong> and set a CNAME for <code>www</code>. DNS propagation typically takes 15 minutes to 24 hours.</p>
          <h2>SSL Certificate</h2>
          <p>Once DNS resolves, click <strong>Activate Free SSL</strong> in Domain Manager to provision an auto-renewing Let's Encrypt certificate.</p>
        </main>
        </body></html>
        """,
    ),
    FixturePage(
        url="https://support.brilliantdirectories.com/support/solutions/articles/12000008001-checkout-add-ons-coupons",
        lastmod="2026-11-19",
        category="Payments & Billing",
        folder="Checkout & Coupons",
        html="""
        <html><body>
        <main class="article-body">
          <div class="breadcrumbs">Payments &amp; Billing &gt; Checkout &amp; Coupons</div>
          <h1>Checkout Promo Codes, Taxes, and Custom Checkout Fields</h1>
          <h2>Promo Codes and Tax Settings</h2>
          <p>Built-in checkout supports percentage or fixed-amount promo codes under <strong>Finance &rarr; Promo Codes</strong> and configurable regional tax rates under <strong>Finance &rarr; Tax Settings</strong>.</p>
          <h2>Checkout Field Customization</h2>
          <p>Standard signup/checkout forms can be edited in <strong>Toolbox &rarr; Form Manager</strong>. Multi-vendor split payouts, multi-item cart upsell drawers, and custom shipping carrier rate calculators are not native checkout features.</p>
        </main>
        </body></html>
        """,
    ),
    FixturePage(
        url="https://support.brilliantdirectories.com/support/solutions/articles/12000009001-post-types-and-listings",
        lastmod="2026-11-01",
        category="Content & Posts",
        folder="Post Types",
        html="""
        <html><body>
        <main class="article-body">
          <div class="breadcrumbs">Content &amp; Posts &gt; Post Types</div>
          <h1>Creating and Editing Custom Post Types and Product Listings</h1>
          <h2>Post Settings</h2>
          <p>Admins can configure Products, Events, Classifieds, Coupons, and Articles under <strong>My Content &rarr; Edit Post Settings</strong>, including per-plan posting limits and approval moderation.</p>
        </main>
        </body></html>
        """,
    ),
    FixturePage(
        url="https://support.brilliantdirectories.com/support/solutions/articles/12000010001-legacy-filter-note",
        lastmod="2026-10-01",
        category="Search & Directory",
        folder="Legacy",
        html="""
        <html><body>
        <main class="article-body">
          <div class="breadcrumbs">Search &amp; Directory &gt; Legacy</div>
          <h1>Legacy Search Compatibility Toggle</h1>
          <p>Older themes from before 2023 include a compatibility switch in Advanced Settings.</p>
          <img src="https://support.brilliantdirectories.com/images/blurry-legacy-screen.png"
               alt="Legacy Compatibility Screen" />
        </main>
        </body></html>
        """,
    ),
]


DELTA_FIXTURES_MODIFIED_AND_ADDED: list[FixturePage] = [
    # Modified article (logo width updated from 280px to 320px)
    FixturePage(
        url="https://support.brilliantdirectories.com/support/solutions/articles/12000001001-upload-website-logo",
        lastmod="2026-12-12",
        category="Design & Branding",
        folder="Logo & Header",
        html="""
        <html><body>
        <main class="article-body">
          <div class="breadcrumbs">Design &amp; Branding &gt; Logo &amp; Header</div>
          <h1>How to Upload and Resize Your Website Logo</h1>
          <h2>Prerequisites</h2>
          <p>Before uploading a logo, prepare a transparent PNG, WebP, or SVG file under 2 MB.</p>
          <h2>Uploading the Main Logo</h2>
          <ol>
            <li>Log into your Brilliant Directories Admin Dashboard.</li>
            <li>Navigate to <strong>Settings &rarr; Design Settings</strong>.</li>
            <li>Stay on the <strong>General</strong> tab and locate the Website Logo section.</li>
            <li>Click <strong>Upload Image</strong>, select your logo, and click <strong>Save Settings</strong>.</li>
          </ol>
          <h2>Logo Size Limits</h2>
          <table>
            <thead><tr><th>Setting</th><th>Default Value</th><th>Notes</th></tr></thead>
            <tbody>
              <tr><td>Max Logo Width</td><td>320 px</td><td>Updated default in 2026 release</td></tr>
              <tr><td>Mobile Logo Height</td><td>48 px</td><td>Auto-scales below 768px</td></tr>
            </tbody>
          </table>
        </main>
        </body></html>
        """,
    ),
    # Newly added article
    FixturePage(
        url="https://support.brilliantdirectories.com/support/solutions/articles/12000011001-export-member-csv",
        lastmod="2026-12-12",
        category="Members & Plans",
        folder="Import & Export",
        html="""
        <html><body>
        <main class="article-body">
          <div class="breadcrumbs">Members &amp; Plans &gt; Import &amp; Export</div>
          <h1>How to Export Member Data to CSV</h1>
          <p>Admins with Export permissions can export filtered member lists from <strong>Members &rarr; Search Members &rarr; Export Results</strong> as UTF-8 CSV files.</p>
        </main>
        </body></html>
        """,
    ),
]


def build_fixture_sitemap_xml(pages: list[FixturePage]) -> str:
    """Generate a valid Sitemap XML string for a list of fixture pages."""
    entries = []
    for p in pages:
        entries.append(
            f"  <url>\n    <loc>{p.url}</loc>\n    <lastmod>{p.lastmod}</lastmod>\n  </url>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(entries)
        + "\n</urlset>\n"
    )
