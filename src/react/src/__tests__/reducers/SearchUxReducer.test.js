import reducer from '../../reducers/SearchUxReducer';
import {
    completeFetchFacets,
    completeFetchFacetValues,
    failFetchFacets,
    startFetchFacets,
    toggleFacetExpanded,
} from '../../actions/searchUx';
import { completeFetchFacilities } from '../../actions/facilities';

const initial = reducer(undefined, { type: '@@INIT' });

describe('SearchUxReducer', () => {
    it('stores counts, and marks them unavailable when the server cannot count', () => {
        const fetching = reducer(initial, startFetchFacets());
        expect(fetching.facets.fetching).toBe(true);

        const done = reducer(
            fetching,
            completeFetchFacets({ data: { available: true, total: 3 } }),
        );
        expect(done.facets.data.total).toBe(3);
        expect(done.facets.unavailable).toBe(false);

        const unsupported = reducer(
            done,
            completeFetchFacets({ data: { available: false } }),
        );
        expect(unsupported.facets.data).toBeNull();
        expect(unsupported.facets.unavailable).toBe(true);

        expect(reducer(done, failFetchFacets()).facets.unavailable).toBe(true);
    });

    it('keeps expanded value lists per facet', () => {
        const expanded = reducer(
            initial,
            toggleFacetExpanded({ key: 'countries', expanded: true }),
        );
        const values = reducer(
            expanded,
            completeFetchFacetValues({
                key: 'countries',
                data: { available: true, facets: { countries: { values: [] } } },
            }),
        );
        expect(values.expanded.countries).toBe(true);
        expect(values.expandedValues.countries).toEqual({ values: [] });
    });
});

describe('counts that come with the list page', () => {
    it('are stored from the list response', () => {
        const state = reducer(
            undefined,
            completeFetchFacilities({
                data: { features: [], facets: { available: true, total: 7 } },
            }),
        );
        expect(state.facets.data.total).toBe(7);
        expect(state.facets.unavailable).toBe(false);
    });

    it('mark the panel unavailable when Postgres served the page', () => {
        const state = reducer(
            undefined,
            completeFetchFacilities({ data: { facets: { available: false } } }),
        );
        expect(state.facets.data).toBeNull();
        expect(state.facets.unavailable).toBe(true);
    });

    it('leave the counts alone when the page came without them', () => {
        const before = reducer(
            undefined,
            completeFetchFacets({ data: { available: true, total: 3 } }),
        );
        const after = reducer(
            before,
            completeFetchFacilities({ data: { features: [] } }),
        );
        expect(after.facets.data.total).toBe(3);
    });
});
