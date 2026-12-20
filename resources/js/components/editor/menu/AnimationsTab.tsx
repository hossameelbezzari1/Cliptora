import { PresetCatalogTab } from './PresetCatalogTab'
import type { SmartLibraryModel } from '../library/useSmartLibrary'

export function AnimationsTab({ library }: { library: SmartLibraryModel }) {
  return <PresetCatalogTab library={library} tab="animations"/>
}
