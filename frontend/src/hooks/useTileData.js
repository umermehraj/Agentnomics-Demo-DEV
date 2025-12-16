import { useCallback, useEffect, useMemo, useState } from 'react';
import { getOrFetchTile, bustTile, normalizeSignature } from '../utils/tileCache';

export function useTileData(opts) {
  const {
    tile,
    reportId,
    fetcher,
    extras = {},
    ttlMs = 1000 * 60 * 60 * 12,
  } = opts;

  const signature = useMemo(
    () =>
      normalizeSignature({
        reportId,
        tileId: tile?.id,
        prompt: tile?.prompt ?? tile?.question ?? '',
        filters: extras.filters ?? null,
        sort: extras.sort ?? null,
        storeIds: extras.storeIds ?? [],
        storeVersions: extras.storeVersions ?? {},
        llmConfigVersion: extras.llmConfigVersion ?? 1,
        toolsVersion: extras.toolsVersion ?? 1,
        asOfDate: extras.asOfDate ?? null,
        userScope: extras.userScope ?? null,
      }),
    [
      reportId,
      tile?.id,
      tile?.prompt,
      tile?.question,
      extras.filters,
      extras.sort,
      JSON.stringify(extras.storeIds ?? []),
      JSON.stringify(extras.storeVersions ?? {}),
      extras.llmConfigVersion,
      extras.toolsVersion,
      extras.asOfDate,
      extras.userScope,
    ]
  );

  const [state, setState] = useState({ data: null, loading: false, error: null, from: null, cacheKey: null });

  const load = useCallback(async () => {
    setState((s) => ({ ...s, loading: true, error: null }));
    try {
      const { data, from, cacheKey } = await getOrFetchTile({
        signature,
        fetcher,
        ttlMs,
      });
      setState({ data, loading: false, error: null, from, cacheKey });
      return data;
    } catch (e) {
      setState({ data: null, loading: false, error: e, from: null, cacheKey: null });
      throw e;
    }
  }, [signature, fetcher, ttlMs]);

  useEffect(() => {
    if (tile?.id) load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tile?.id, load]);

  const refresh = useCallback(async () => {
    await bustTile(signature);
    return load();
  }, [signature, load]);

  return { ...state, refresh, signature };
}
