# Make a short film

A video needs no website. Ask for a film, a story or a scene of up to five minutes, in the app or from your agent:

> A three-minute short film about an old lighthouse keeper who finds a message in a bottle and answers it.

Crimson writes the story, the lines and a cast. It makes one picture of every person, place and thing that comes back, and films each shot with those pictures, so they look the same throughout. Your dog, your product or a drawing can play a part, too, from a picture of your own. Change a look or a line, and only the clips it touches have to be made again.

Pictures and film come from a paid model. With Google, a film costs about 7 cents a second, so three minutes come to about $13. In the app, **Make all** next to **Export** makes everything that is missing in one go and shows the total. `crimson render` and your agent say it first, and above $2 they make nothing until you name a budget:

```sh
crimson init "The keeper" --id keeper
crimson plan keeper --brief "A one-minute short film about an old lighthouse keeper who finds a message in a bottle and answers it."
crimson cast keeper                # who is in it, and what they look like
crimson render keeper --budget 5
```
