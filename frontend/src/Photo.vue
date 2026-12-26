<script setup>
defineProps({ item: { type: Object, required: true } });
</script>
<template>
  <img v-if="item.photo" class="product-photo" :src="item.photo" :alt="item.title" loading="lazy">
  <div v-else-if="item.image_slot !== null && item.image_slot !== undefined" class="product-photo photo-tile"
    :style="{ backgroundPosition: ((item.image_slot % 3) * 50) + '% ' + (Math.floor(item.image_slot / 3) * 50) + '%' }"
    role="img" :aria-label="item.title + '示意图'"></div>
  <div v-else class="product-photo placeholder">{{ item.category_label }} · 暂无实拍</div>
</template>
