/**
 * TRAVELMATE AI — Platform Currency Service
 *
 * Contract & Architectural Invariant:
 * The backend platform currently operates on EUR (€) across all trips,
 * dashboard summaries, budget reconciliation, and AI concierge planning.
 *
 * The backend does not support user-selected or destination-specific
 * trip currencies in the database schema. While an offline dataset file
 * exists for Lisbon in the repository (data/destinations/lisbon.json, priced in EUR),
 * client-side resolution must not claim confirmed runtime database resolution,
 * as the development database may contain unseeded destination tables.
 *
 * All destinations deterministically resolve to EUR (€) as the standard
 * platform currency without claiming unsupported runtime database confirmation.
 */

export interface DestinationCurrencyInfo {
  code: string;
  symbol: string;
  isPlatformDefault: boolean;
  hasCuratedDataset: boolean;
  datasetName?: string;
  isCatalogMatch: boolean; // Strictly false: client cannot confirm runtime DB state
  isRuntimeDatabaseConfirmed: boolean;
}

export const PLATFORM_CURRENCY = {
  code: 'EUR',
  symbol: '€',
  name: 'Euro',
} as const;

/**
 * Curated offline datasets present in data/destinations/ repository directory.
 * NOTE: Presence in repository files does NOT guarantee active database rows
 * at runtime.
 */
export const KNOWN_DATASET_DESTINATIONS: Record<
  string,
  { datasetName: string; country: string }
> = {
  lisbon: { datasetName: 'Lisbon, Portugal', country: 'Portugal' },
  'lisbon, portugal': { datasetName: 'Lisbon, Portugal', country: 'Portugal' },
};

/**
 * Common destination suggestions for the user interface.
 * All destinations operate under the standard platform currency (EUR).
 */
export const POPULAR_DESTINATIONS = [
  { name: 'Lisbon, Portugal', code: 'EUR', symbol: '€' },
  { name: 'Paris, France', code: 'EUR', symbol: '€' },
  { name: 'Tokyo, Japan', code: 'EUR', symbol: '€' },
  { name: 'London, UK', code: 'EUR', symbol: '€' },
  { name: 'New York, USA', code: 'EUR', symbol: '€' },
];

/**
 * Resolves currency for any trip destination.
 * Under the current backend contract, always returns EUR (€) as platform default.
 * Does NOT claim runtime database confirmation.
 */
export function resolveDestinationCurrency(destinationText: string): DestinationCurrencyInfo {
  const clean = destinationText.trim().toLowerCase();
  const hasDataset = Boolean(
    clean &&
      Object.keys(KNOWN_DATASET_DESTINATIONS).some(
        (key) => clean === key || clean.startsWith(key) || clean.includes(key)
      )
  );

  return {
    code: PLATFORM_CURRENCY.code,
    symbol: PLATFORM_CURRENCY.symbol,
    isPlatformDefault: true,
    hasCuratedDataset: hasDataset,
    datasetName: hasDataset ? 'Lisbon, Portugal' : undefined,
    isCatalogMatch: false, // Do not claim runtime DB catalog confirmation
    isRuntimeDatabaseConfirmed: false,
  };
}
