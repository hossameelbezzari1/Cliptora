
import { useState } from 'react'

import {
  Boxes,
  Grid2X2,
  Layers3,
  List,
  Search,
  Shapes,
  Type,
  Scan,
} from 'lucide-react'

import { Drawer } from '../../ui/Drawer'

import {
  LibraryToolbar,
  type ToolbarAction,
} from '../../ui/LibraryToolbar'

import type {
  SearchFilterOption,
} from '../../ui/SearchFilter'

import { shapeCategory } from '../library/ComponentThumbnail'
import { shapes } from '../../../lib/catalog'

import { AllComponentsTab } from '../library/AllComponentsTab'
import { TextComponentsTab } from '../library/TextComponentsTab'
import { ShapesComponentsTab } from '../library/ShapesComponentsTab'
import { BlurComponentsTab } from '../library/BlurComponentsTab'
import { MyComponentsTab } from '../library/MyComponentsTab'

import type {
  ComponentCategory,
  SmartLibraryModel,
} from '../library/useSmartLibrary'

// ==================================================
// Categories
// ==================================================

const categories: SearchFilterOption<ComponentCategory>[] = [
  {
    value: 'All',
    label: 'All',
    icon: <Layers3 size={14}/>,
  },
  {
    value: 'Text',
    label: 'Text',
    icon: <Type size={14}/>,
  },
  {
    value: 'Shapes',
    label: 'Shapes',
    icon: <Shapes size={14}/>,
  },
  {
    value: 'Blur',
    label: 'Blur',
    icon: <Scan size={14}/>,
  },
]

// ==================================================
// Components Tab
// ==================================================

export function ComponentsTab({
  library,
}: {
  library: SmartLibraryModel
}) {
  const {
    search,
    setSearch,

    componentCategory,
    setComponentCategory,

    componentView,
    setComponentView,

    cardSize,
    setCardSize,

    visible,
    folder,
  } = library

  // Drawer state

  const [drawerOpen, setDrawerOpen] = useState(false)
  const [savedSearch, setSavedSearch] = useState('')

  // Active category

  const activeCategory: ComponentCategory =
    componentCategory === 'Saved'
      ? 'All'
      : componentCategory

  const builtinSearch = drawerOpen
    ? savedSearch
    : search

  // Counts

  const visibleCount = shapes.filter(shape =>
    (
      activeCategory === 'All' ||
      activeCategory === shapeCategory(shape)
    ) &&
    shape
      .toLowerCase()
      .includes(builtinSearch.toLowerCase()),
  ).length

  const savedCount = visible.filter(item =>
    item.kind === 'component' ||
    item.kind === 'group',
  ).length

  // Drawer handlers

  const handleOpenDrawer = () => {
    setSavedSearch(search)
    setSearch('')
    setDrawerOpen(true)
  }

  const handleCloseDrawer = () => {
    setSearch(savedSearch)
    setDrawerOpen(false)
  }

  // Built-in library

  const builtinLibrary: SmartLibraryModel = {
    ...library,
    search: builtinSearch,
    componentCategory: activeCategory,
  }

  // ==================================================
  // Toolbar configuration
  // ==================================================

  const toolbarActions: ToolbarAction[] = [
    {
      id: 'card-size',

      label:
        cardSize === 'compact'
          ? 'Comfortable cards'
          : 'Compact cards',

      icon: <Shapes size={15}/>,

      active: cardSize === 'compact',

      onClick: () =>
        setCardSize(size =>
          size === 'compact'
            ? 'comfortable'
            : 'compact',
        ),
    },

    {
      id: 'grid',
      label: 'Grid view',
      icon: <Grid2X2 size={15}/>,

      active: componentView === 'grid',

      separatorBefore: true,

      onClick: () =>
        setComponentView('grid'),
    },

    {
      id: 'list',
      label: 'List view',
      icon: <List size={15}/>,

      active: componentView === 'list',

      onClick: () =>
        setComponentView('list'),
    },

    {
      id: 'saved',
      label: 'My Components',
      icon: <Boxes size={16}/>,

      active: drawerOpen,
      accent: true,

      opensDrawer: true,
      separatorBefore: true,

      onClick: handleOpenDrawer,
    },
  ]

  // ==================================================
  // Render
  // ==================================================

  return (
    <section
      className="
        relative

        flex w-full min-w-0 min-h-0
        flex-1 flex-col

        overflow-y-auto
        overflow-x-hidden

        overscroll-contain

        text-gray-900
        dark:text-white

        [scrollbar-width:thin]
        [scrollbar-color:var(--cl-scrollbar-thumb,#9ca3af)_transparent]
      "
      data-components-layout="single"
    >

      {/* Shared toolbar */}

      <LibraryToolbar<ComponentCategory>
        search={builtinSearch}
        onSearchChange={setSearch}

        placeholder="Search components..."

        filter={{
          value: activeCategory,
          onChange: setComponentCategory,
          options: categories,
          defaultValue: 'All',
        }}

        count={visibleCount}
        countLabel="components"

        actions={toolbarActions}

        disabled={drawerOpen}
      />

      {/* Components content */}

      <div
        className="
          relative z-0
          min-w-0 flex-1
          px-1 pt-2 pb-3
        "
      >
        {activeCategory === 'All' && (
          <AllComponentsTab
            library={builtinLibrary}
            includeSaved={false}
          />
        )}

        {activeCategory === 'Text' && (
          <TextComponentsTab
            library={builtinLibrary}
          />
        )}

        {activeCategory === 'Shapes' && (
          <ShapesComponentsTab
            library={builtinLibrary}
          />
        )}

        {activeCategory === 'Blur' && (
          <BlurComponentsTab
            library={builtinLibrary}
          />
        )}

        {/* Empty state */}

        {visibleCount === 0 && (
          <div
            className="
              flex flex-col
              items-center justify-center gap-2

              rounded-xl
              border border-dashed
              border-gray-200
              dark:border-white/10

              px-4 py-8
              text-center
            "
          >
            <Search
              size={24}
              className="text-gray-400"
            />

            <span
              className="
                text-xs font-medium
                text-gray-600
                dark:text-gray-300
              "
            >
              No matching components
            </span>

            <span
              className="
                text-[10px]
                text-gray-400
                dark:text-gray-500
              "
            >
              Try another search or category.
            </span>

            {builtinSearch && (
              <button
                type="button"
                disabled={drawerOpen}

                onClick={() => setSearch('')}

                className="
                  mt-1 rounded-lg

                  bg-violet-100
                  dark:bg-violet-500/15

                  px-3 py-1.5

                  text-[11px]
                  font-medium

                  text-violet-700
                  dark:text-violet-300

                  hover:bg-violet-200
                  dark:hover:bg-violet-500/25

                  disabled:opacity-50
                "
              >
                Clear search
              </button>
            )}
          </div>
        )}
      </div>

      {/* My Components drawer */}

      <Drawer
        open={drawerOpen}
        onClose={handleCloseDrawer}

        title="My Components"
        description="Manage your saved components and groups"

        icon={<Boxes size={20}/>}

        side="right"
        size="md"

        closeOnEscape
        closeOnBackdrop

        footer={
          <div
            className="
              flex items-center
              justify-between gap-2

              text-[11px]
              text-gray-500
              dark:text-gray-400
            "
          >
            <span>
              {savedCount}{' '}
              {savedCount === 1
                ? 'saved element'
                : 'saved elements'}
            </span>

            <span>
              {folder === null
                ? 'Root folder'
                : 'Current folder'}
            </span>
          </div>
        }
      >

        {/* Shared toolbar without category filter */}

        <LibraryToolbar
          search={search}
          onSearchChange={setSearch}

          placeholder="Search saved components..."

          topOffset={-16}

          className="mb-3"
        />

        <MyComponentsTab library={library}/>

      </Drawer>

    </section>
  )
}
