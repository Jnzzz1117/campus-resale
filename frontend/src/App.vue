<script setup>
import { onMounted, ref } from "vue";
import { useRoute } from "vue-router";
import { cookie, getSession, loginUrl, session } from "./http.js";
const route = useRoute();
const error = ref("");
onMounted(async () => {
  try { await getSession(); } catch (e) { error.value = e.message; }
});
</script>

<template>
  <header class="header">
    <div class="frame topbar">
      <RouterLink to="/" class="logo"><img :src="'/static/market/brand.svg'" alt="">拾集</RouterLink>
      <nav aria-label="主导航">
        <RouterLink to="/">商品集市</RouterLink>
        <RouterLink to="/price/">定价参考</RouterLink>
        <RouterLink to="/sell/">智能帮卖</RouterLink>
        <RouterLink to="/mine/">我的发布</RouterLink>
        <RouterLink to="/orders/">我的订单</RouterLink>
      </nav>
      <div class="account">
        <template v-if="session.user">
          <span>{{ session.user.name }}</span>
          <form method="post" action="/accounts/logout/">
            <input type="hidden" name="csrfmiddlewaretoken" :value="cookie('csrftoken')">
            <button class="text-button" type="submit">退出</button>
          </form>
        </template>
        <a v-else :href="loginUrl('/app' + route.fullPath)">登录</a>
        <RouterLink class="primary-link" to="/sell/">＋ 发布闲置</RouterLink>
      </div>
    </div>
  </header>
  <main class="frame main">
    <ElAlert v-if="error" :title="error" type="error" show-icon/>
    <RouterView :key="route.path" />
  </main>
  <footer class="footer"><div class="frame">
    <span>拾集 · 校园二手交易</span>
    <div><RouterLink to="/dashboard/">运行状态</RouterLink><a href="/?legacy=1">经典版</a></div>
  </div></footer>
</template>
