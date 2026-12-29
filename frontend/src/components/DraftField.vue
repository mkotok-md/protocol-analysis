<script setup lang="ts">
import type { Extracted, Problem } from '../api/drafts'

defineProps<{
  label: string
  field: Extracted | null
  problems: Problem[]
  selected: boolean
}>()
defineEmits<{ select: [field: Extracted] }>()
</script>

<template>
  <div class="text-sm">
    <div class="flex items-baseline gap-2">
      <span class="w-36 shrink-0 text-slate-500">{{ label }}</span>
      <button
        v-if="field"
        type="button"
        class="min-w-0 rounded px-1.5 py-0.5 text-left wrap-anywhere text-slate-900 hover:bg-amber-100"
        :class="selected ? 'bg-amber-200' : 'bg-slate-100'"
        :aria-pressed="selected"
        :title="`Page ${field.source_page}: ${field.source_quote}`"
        @click="$emit('select', field)"
      >
        {{ field.unit ? `${field.value} ${field.unit}` : field.value }}
        <span class="ml-1 text-xs text-slate-500">p. {{ field.source_page }}</span>
      </button>
      <span v-else class="px-1.5 text-slate-400 italic">Not stated</span>
    </div>
    <p
      v-for="problem in problems"
      :key="problem.code"
      class="mt-1 ml-38 text-xs"
      :class="problem.severity === 'error' ? 'text-red-700' : 'text-amber-700'"
    >
      <strong>{{ problem.severity === 'error' ? 'Error' : 'Warning' }}:</strong>
      {{ problem.message }}
    </p>
  </div>
</template>
