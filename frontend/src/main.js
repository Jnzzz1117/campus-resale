import { createApp } from "vue";
import { createRouter, createWebHistory } from "vue-router";
import { ElAlert, ElButton, ElInput, ElOption, ElPagination, ElSelect, ElTag } from "element-plus";
import "element-plus/dist/index.css";
import "./style.css";
import App from "./App.vue";
import Catalog from "./Catalog.vue";
import Product from "./Product.vue";
import Mine from "./Mine.vue";
import Orders from "./Orders.vue";
import Wallet from "./Wallet.vue";
import Conversation from "./Conversation.vue";
import Sell from "./Sell.vue";
import Quote from "./Quote.vue";
import Dashboard from "./Dashboard.vue";

const router = createRouter({
  history: createWebHistory("/app/"),
  routes: [
    { path: "/", component: Catalog },
    { path: "/goods/:id/", component: Product },
    { path: "/mine/", component: Mine },
    { path: "/wallet/", component: Wallet },
    { path: "/orders/", component: Orders },
    { path: "/orders/:id/", component: Conversation },
    { path: "/sell/:id?/", component: Sell },
    { path: "/price/", component: Quote },
    { path: "/dashboard/", component: Dashboard },
    { path: "/:pathMatch(.*)*", redirect: "/" },
  ],
  scrollBehavior: () => ({ top: 0 }),
});
const app = createApp(App);
for (const component of [ElAlert, ElButton, ElInput, ElOption, ElPagination, ElSelect, ElTag]) {
  app.component(component.name, component);
}
app.use(router).mount("#app");
