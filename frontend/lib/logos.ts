/** Companies with a picture in public/logos. Others show their first letter. */
const LOGOS = new Set(
  "affirm airbnb akuna-capital asana benchling block brex c3-ai carta celonis chime cloudflare coinbase coursera databricks datadog discord docker dropbox drw duolingo elastic faire figma fivetran flexport gitlab glean gusto hubspot hudson-river-trading imc instacart intercom jane-street jump-trading lucid-motors lyft mongodb nextdoor notion nuro okta openai optiver oscar-health outreach pagerduty palantir pinterest plaid point72 pure-storage qualtrics quora ramp reddit riot-games robinhood roblox rubrik samsara scale-ai sentry snowflake sofi squarespace stripe stubhub sumo-logic tower-research-capital twilio twitch uipath vanta veeva-systems verkada waymo zocdoc zoox zscaler".split(" "),
);

export function logoFor(company: string): string | null {
  const slug = company.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  return LOGOS.has(slug) ? `/logos/${slug}.png` : null;
}
