;; Pingus 0.7.6's data/controller/default.scm without the pause (P), fast-forward (F, Space),
;; single-step (S), armageddon (A) and escape bindings, for the desktop bridge (profile.py).
(pingus-controller
 (standard-keyboard
  (sdl:keyboard))

  (standard-pointer
    (sdl:mouse-pointer))

  (standard-scroller
   (core:button-scroller
    (up    (sdl:keyboard-button (key "up")))
    (down  (sdl:keyboard-button (key "down")))
    (left  (sdl:keyboard-button (key "left")))
    (right (sdl:keyboard-button (key "right")))))

  (primary-button
    (sdl:mouse-button (button 1)))

  (secondary-button
    (sdl:mouse-button (button 2))
    (sdl:mouse-button (button 3)))

  (action-up-button
   (sdl:mouse-button (button 4)))

  (action-down-button
   (sdl:keyboard-button (key "tab"))
   (sdl:mouse-button (button 5)))

  (action-1-button  (sdl:keyboard-button (key "1")))
  (action-2-button  (sdl:keyboard-button (key "2")))
  (action-3-button  (sdl:keyboard-button (key "3")))
  (action-4-button  (sdl:keyboard-button (key "4")))
  (action-5-button  (sdl:keyboard-button (key "5")))
  (action-6-button  (sdl:keyboard-button (key "6")))
  (action-7-button  (sdl:keyboard-button (key "7")))
  (action-8-button  (sdl:keyboard-button (key "8")))
  (action-9-button  (sdl:keyboard-button (key "9")))
  (action-10-button (sdl:keyboard-button (key "0")))
  )

;; EOF ;;
