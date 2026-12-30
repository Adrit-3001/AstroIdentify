/** Shows the server's real retention period; the page's own text is the default setting. */
import { fetchConfig } from './analyze/api.js';

try {
  const { retention_hours: hours } = await fetchConfig();
  document.getElementById('retention').textContent = `${hours} ${hours === 1 ? 'hour' : 'hours'}`;
} catch {
  // Static preview without the analysis server: keep the default.
}
