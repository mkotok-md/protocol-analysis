<script setup lang="ts">
import { computed, nextTick, ref, useTemplateRef, watch } from 'vue'
import type { Extracted } from '../api/drafts'
import { fetchProtocol, type ProtocolDetail } from '../api/protocols'
import { findQuote } from '../lib/findQuote'

const props = defineProps<{ protocolId: number; source: Extracted | null }>()

const protocol = ref<ProtocolDetail | null>(null)
const error = ref<string | null>(null)
const container = useTemplateRef('container')

/** The pages, with the one holding the selected quote split around it. */
const pages = computed(() =>
  (protocol.value?.pages ?? []).map((page) => {
    const source = props.source?.source_page === page.page_number ? props.source : null
    const found = source && findQuote(page.text, source.source_quote)
    return {
      number: page.page_number,
      before: found ? page.text.slice(0, found.start) : page.text,
      quote: found ? page.text.slice(found.start, found.end) : '',
      after: found ? page.text.slice(found.end) : '',
      isSource: source !== null,
      blank: !page.text.trim(),
    }
  }),
)
const sourceMissing = computed(
  () => props.source !== null && !pages.value.some((page) => page.isSource),
)

watch(
  () => props.source,
  async (source) => {
    if (!source) return
    await nextTick()
    const panel = container.value
    const page = panel?.querySelector('[data-source]')
    const target = page?.querySelector('mark') ?? page
    if (!panel || !target) return
    if (panel.scrollHeight > panel.clientHeight) {
      // Move only this panel, so the clicked value stays where it is.
      const offset = target.getBoundingClientRect().top - panel.getBoundingClientRect().top
      panel.scrollTop += offset - panel.clientHeight / 3
    } else {
      target.scrollIntoView({ block: 'center' }) // narrow screens: the panel is below the draft
    }
  },
)

watch(
  () => props.protocolId,
  async (id, _previous, onCleanup) => {
    const controller = new AbortController()
    onCleanup(() => controller.abort())
    protocol.value = null
    error.value = null
    try {
      protocol.value = await fetchProtocol(id, controller.signal)
    } catch (e) {
      if (controller.signal.aborted) return
      error.value = e instanceof Error ? e.message : String(e)
    }
  },
  { immediate: true },
)
</script>

<template>
  <section
    ref="container"
    class="overflow-y-auto rounded-xl border border-slate-200 bg-white p-6 shadow-sm lg:sticky lg:top-6 lg:max-h-[calc(100vh-3rem)]"
  >
    <p v-if="error" role="alert" class="rounded-md bg-red-50 p-3 text-sm text-red-700">
      Can't load the protocol: {{ error }}
    </p>
    <p v-else-if="!protocol" role="status" class="text-sm text-slate-500">Loading…</p>
    <template v-else>
      <h2 class="mb-4 text-lg font-semibold wrap-anywhere text-slate-900">{{ protocol.title }}</h2>
      <p v-if="sourceMissing" class="mb-4 rounded-md bg-red-50 p-3 text-sm text-red-700">
        The draft cites page {{ source?.source_page }}, which doesn't exist.
      </p>
      <article
        v-for="page in pages"
        :key="page.number"
        :data-source="page.isSource || undefined"
        class="mb-6 last:mb-0"
      >
        <h3 class="mb-2 text-sm font-semibold text-slate-500">Page {{ page.number }}</h3>
        <p v-if="page.isSource && !page.quote" class="mb-2 text-sm text-amber-700">
          Can't highlight this quote on the page: “{{ source?.source_quote }}”
        </p>
        <p
          v-if="!page.blank"
          class="rounded-md bg-slate-50 p-4 text-sm wrap-anywhere whitespace-pre-wrap text-slate-800"
        >{{ page.before }}<mark v-if="page.quote" class="rounded bg-amber-200">{{ page.quote }}</mark>{{ page.after }}</p>
        <p v-else class="text-sm text-slate-500 italic">No text on this page.</p>
      </article>
    </template>
  </section>
</template>
