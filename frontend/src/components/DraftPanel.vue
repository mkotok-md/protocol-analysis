<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import {
  createDraft,
  fetchLatestDrafts,
  type Configuration,
  type Draft,
  type Extracted,
  type Problem,
} from '../api/drafts'
import DraftField from './DraftField.vue'

// Mount it with a key per protocol, so nothing carries over from the last one.
const props = defineProps<{ protocolId: number }>()
const emit = defineEmits<{ source: [source: Extracted | null] }>()

const POLL_MS = 1500

const LABELS: Record<string, string> = {
  name: 'Name',
  format: 'Format',
  target: 'Target',
  sample_type: 'Sample type',
  well_count: 'Wells',
  volume_per_well: 'Volume per well',
  role: 'Role',
  concentration: 'Concentration',
  dilution: 'Dilution 1 in',
  order: 'Order',
  action: 'Action',
  duration: 'Duration',
  temperature: 'Temperature',
  wash_cycles: 'Wash cycles',
  wavelength: 'Wavelength',
  reference_wavelength: 'Reference',
  top_concentration: 'Top concentration',
  dilution_factor: 'Dilution factor',
  number_of_points: 'Points',
}

interface Row {
  path: string
  label: string
  field: Extracted | null
}
interface Group {
  title: string
  rows: Row[]
}

/** The newest run, and the draft on screen: the newest one that succeeded. */
const run = ref<Draft | null>(null)
const draft = ref<Draft | null>(null)
const loaded = ref(false)
const starting = ref(false)
const error = ref<string | null>(null)
const selectedPath = ref<string | null>(null)
let controller: AbortController | null = null
let timer: number | undefined
let unmounted = false

const working = computed(
  () => starting.value || run.value?.status === 'queued' || run.value?.status === 'running',
)

function rows(path: string, fields: Record<string, Extracted | null>): Row[] {
  return Object.entries(fields).map(([key, field]) => ({
    path: `${path}.${key}`,
    label: LABELS[key] ?? key,
    field,
  }))
}

function groupsOf(configuration: Configuration): Group[] {
  return [
    { title: 'Assay', rows: rows('assay', configuration.assay) },
    { title: 'Plate', rows: rows('plate', configuration.plate) },
    ...configuration.reagents.map((reagent, i) => ({
      title: `Reagent ${i + 1}`,
      rows: rows(`reagents[${i}]`, reagent),
    })),
    ...configuration.steps.map((step, i) => ({
      title: `Step ${i + 1}`,
      rows: rows(`steps[${i}]`, step),
    })),
    { title: 'Readout', rows: rows('readout', configuration.readout) },
    { title: 'Standard curve', rows: rows('standard_curve', configuration.standard_curve) },
  ]
}

const groups = computed(() =>
  draft.value?.configuration ? groupsOf(draft.value.configuration) : [],
)
const problems = computed(() => draft.value?.problems ?? [])
const errorCount = computed(() => problems.value.filter((p) => p.severity === 'error').length)
const warningCount = computed(() => problems.value.length - errorCount.value)

/** Problems about a whole section or list have no field to sit next to. */
const generalProblems = computed(() => {
  const shown = new Set(groups.value.flatMap((group) => group.rows.map((row) => row.path)))
  return problems.value.filter((problem) => !shown.has(problem.field))
})

function problemsOf(path: string): Problem[] {
  return problems.value.filter((problem) => problem.field === path)
}

async function load(): Promise<void> {
  if (unmounted) return
  controller?.abort()
  window.clearTimeout(timer)
  const current = new AbortController()
  controller = current
  try {
    const drafts = await fetchLatestDrafts(props.protocolId, current.signal)
    if (drafts.last_successful?.id !== draft.value?.id) clearSelection()
    run.value = drafts.latest
    draft.value = drafts.last_successful
    loaded.value = true
    error.value = null
  } catch (e) {
    if (current.signal.aborted) return
    error.value = e instanceof Error ? e.message : String(e)
  }
  if (working.value) timer = window.setTimeout(load, POLL_MS)
}

async function start(): Promise<void> {
  if (working.value) return
  starting.value = true
  error.value = null
  let failure: string | null = null
  try {
    run.value = await createDraft(props.protocolId)
  } catch (e) {
    failure = e instanceof Error ? e.message : String(e)
  }
  starting.value = false
  await load()
  if (failure) error.value = failure
}

function clearSelection(): void {
  selectedPath.value = null
  emit('source', null)
}

function select(row: Row, field: Extracted): void {
  selectedPath.value = row.path
  emit('source', { ...field }) // a new object, so that clicking it again scrolls again
}

onMounted(load)
onUnmounted(() => {
  unmounted = true
  controller?.abort()
  window.clearTimeout(timer)
})
</script>

<template>
  <section class="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
    <div class="mb-4 flex items-center justify-between gap-3">
      <h2 class="text-lg font-semibold text-slate-900">Draft configuration</h2>
      <button
        type="button"
        class="shrink-0 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 disabled:opacity-50"
        :disabled="working || !loaded"
        @click="start"
      >
        {{ working ? 'Drafting…' : run ? 'Draft again' : 'Draft with AI' }}
      </button>
    </div>

    <p v-if="error" role="alert" class="mb-3 rounded-md bg-red-50 p-3 text-sm text-red-700">
      {{ error }}
      <button type="button" class="ml-2 underline" @click="load">Refresh</button>
    </p>

    <div aria-live="polite">
      <p v-if="working" class="text-sm text-slate-500">
        The AI model is reading the protocol. This can take a minute.
      </p>
      <p
        v-else-if="run?.status === 'failed'"
        class="rounded-md bg-red-50 p-3 text-sm text-red-700"
      >
        No draft was made: {{ run.error }}
        <template v-if="draft">
          Below is the last one, from {{ new Date(draft.created_at).toLocaleString() }}.
        </template>
      </p>
      <p v-else-if="loaded && !run" class="text-sm text-slate-500">
        No draft yet. The AI model fills in a configuration and gives the source of each value.
      </p>
    </div>

    <template v-if="draft?.configuration && !working">
      <p
        class="mt-3 rounded-md p-3 text-sm"
        :class="
          errorCount
            ? 'bg-red-50 text-red-700'
            : warningCount
              ? 'bg-amber-50 text-amber-800'
              : 'bg-emerald-50 text-emerald-800'
        "
      >
        Rule check: {{ errorCount }} {{ errorCount === 1 ? 'error' : 'errors' }},
        {{ warningCount }} {{ warningCount === 1 ? 'warning' : 'warnings' }}.
      </p>
      <ul v-if="generalProblems.length" class="mt-2 list-disc pl-5 text-sm">
        <li
          v-for="problem in generalProblems"
          :key="problem.code + problem.field"
          :class="problem.severity === 'error' ? 'text-red-700' : 'text-amber-700'"
        >
          {{ problem.field }}: {{ problem.message }}
        </li>
      </ul>
      <p class="mt-3 text-xs text-slate-500">
        Written by AI and not yet checked by a person. Click a value to see where it comes from.
      </p>

      <div v-for="group in groups" :key="group.title" class="mt-5">
        <h3 class="mb-2 border-b border-slate-100 pb-1 text-sm font-semibold text-slate-700">
          {{ group.title }}
        </h3>
        <div class="space-y-1.5">
          <DraftField
            v-for="row in group.rows"
            :key="row.path"
            :label="row.label"
            :field="row.field"
            :problems="problemsOf(row.path)"
            :selected="row.path === selectedPath"
            @select="select(row, $event)"
          />
        </div>
      </div>

      <p class="mt-6 text-xs text-slate-500">
        {{ draft.model }}, prompt {{ draft.prompt_version }} ·
        {{ ((draft.duration_ms ?? 0) / 1000).toFixed(1) }} s ·
        {{ (draft.input_tokens ?? 0).toLocaleString() }} tokens in,
        {{ (draft.output_tokens ?? 0).toLocaleString() }} out
      </p>
    </template>
  </section>
</template>
