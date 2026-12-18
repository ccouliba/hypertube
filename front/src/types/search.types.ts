// Search & discovery types — all data shapes for external provider results and Redux state.
import type { components } from "./api"

export type Torrent = components["schemas"]["SearchTorrent"]
export type VideoResult = components["schemas"]["SearchVideo"]
export type PaginatedResults = components["schemas"]["PaginatedSearch"]
export type SearchResponse = components["schemas"]["SearchResponse"]

/** Active tab on the Home page */
export type ActiveTab = "movies" | "tv_shows" | "my_list"

/** Redux state for the search domain */
export interface SearchState {
  query: string
  activeTab: ActiveTab
  movies: VideoResult[]
  tv_shows: VideoResult[]
  localVideos: VideoResult[]
  pages: { movies: number; tv_shows: number; my_list: number }
  totalPages: { movies: number; tv_shows: number; my_list: number }
  totalResults: { movies: number; tv_shows: number; my_list: number }
  loading: boolean
  error: string | null
  currentRequestId: string | null
}
