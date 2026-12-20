import { PresetCatalogTab } from './PresetCatalogTab'
import type { SmartLibraryModel } from '../library/useSmartLibrary'

export function EffectsTab({ library }: { library: SmartLibraryModel }) {
  return <PresetCatalogTab library={library} tab="effects"/>
}
