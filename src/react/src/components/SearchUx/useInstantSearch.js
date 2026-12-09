import { useEffect, useMemo, useRef } from 'react';
import { useDispatch, useSelector } from 'react-redux';
import debounce from 'lodash/debounce';
import get from 'lodash/get';

import { fetchFacets, runInstantSearch } from '../../actions/searchUx';
import { VECTOR_TILE } from '../../util/constants';
import {
    INSTANT_SEARCH_DELAY_MS,
    searchQueryString,
} from '../../util/searchUx';

// Runs the search whenever the filters change (debounced), replacing the
// Search button. The list request carries the facet counts, so a filter
// change is one search. Skips the first render: the page load already
// fetched the list for the URL's filters.
export default function useInstantSearch(enabled) {
    const dispatch = useDispatch();
    const filters = useSelector(state => state.filters);
    const embed = useSelector(state => state.embeddedMap.embed);
    const vectorTilesAreActive = useSelector(state =>
        get(state, ['featureFlags', 'flags', VECTOR_TILE], false),
    );
    const listFetching = useSelector(state =>
        get(state, ['facilities', 'facilities', 'fetching'], false),
    );
    const facets = useSelector(state => state.searchUx.facets);
    const qs = searchQueryString(filters, embed);
    const lastRun = useRef(null);

    const run = useMemo(
        () =>
            debounce(
                () => dispatch(runInstantSearch({ vectorTilesAreActive })),
                INSTANT_SEARCH_DELAY_MS,
            ),
        [dispatch, vectorTilesAreActive],
    );
    useEffect(() => () => run.cancel(), [run]);

    useEffect(() => {
        if (!enabled) return;
        if (lastRun.current === null) {
            lastRun.current = qs;
            return;
        }
        if (lastRun.current !== qs) {
            lastRun.current = qs;
            run();
        }
    }, [enabled, qs, run]);

    // The page-load list can be fetched before the feature flags arrive,
    // and so without counts: fetch them on their own once it settles.
    const needsCounts =
        enabled &&
        !listFetching &&
        !facets.data &&
        !facets.fetching &&
        !facets.unavailable;
    useEffect(() => {
        if (needsCounts) {
            dispatch(fetchFacets());
        }
    }, [needsCounts, dispatch]);
}
